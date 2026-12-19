#include "temporal_join.hpp"
#include "aerospatial_wire.h"
#include "aerospatial_runtime.h"
#include <cmath>
#include <algorithm>
#include <mutex>
#include <stdexcept>

namespace aerospatial {
static bool interpolateImu(const Sample& low,const Stamp& lo,const Sample& high,const Stamp& hi,
                           const PortSchema& port,uint64_t when,uint64_t uncertainty,
                           uint64_t window,Sample& out) noexcept {
    if (!window || window>1'000'000'000 || uncertainty>window || port.kind!=Kind::imu ||
        !lo.sequence || !lo.source_ns || !lo.mapped_ns || lo.stream!=hi.stream ||
        lo.domain!=hi.domain || hi.sequence<=lo.sequence || hi.sequence-lo.sequence!=1 ||
        hi.source_ns<=lo.source_ns || when<=lo.mapped_ns || when>=hi.mapped_ns ||
        lo.arrival_ns<lo.mapped_ns || hi.arrival_ns<hi.mapped_ns ||
        lo.uncertainty_ns>window || hi.uncertainty_ns>window ||
        !matchesPort(port,low) || !matchesPort(port,high)) return false;
    const auto before=when-lo.mapped_ns,after=hi.mapped_ns-when;
    const auto lowError=lo.uncertainty_ns+uncertainty,highError=hi.uncertainty_ns+uncertainty;
    if (lowError>window || highError>window || before>window-lowError || after>window-highError ||
        before<lowError || after<highError) return false;
    const auto fraction=double(before)/double(hi.mapped_ns-lo.mapped_ns);
    Sample value=low;
    for (size_t n=0;n<value.size;++n)
        value.values[n]=(1-fraction)*value.values[n]+fraction*high.values[n];
    if (!matchesPort(port,value)) return false;
    out=value;
    return true;
}

struct TemporalJoin::State {
    struct Port {
        JoinPort contract{};
        std::vector<Observation> queue;
        uint64_t sequence{}, source_ns{}, mapped_ns{};
        uint64_t generation{1}, generation_cutover_ns{};
        uint64_t reorder_period{};
        Stamp retired{};
        void retire(const Stamp& stamp) {
            if (reorder_period && stamp.mapped_ns>retired.mapped_ns) retired=stamp;
        }
    };
    JoinLimits limits;
    std::vector<Port> ports;
    std::unique_ptr<ASResourcePermit, decltype(&as_resource_permit_release)> permit{
        nullptr,as_resource_permit_release};
    mutable std::mutex mutex;
    uint64_t watermark{}, continuity{};
    uint64_t reorder_delay{}, frontier{};
    JoinStats report{};

    explicit State(JoinLimits options):limits(options) {}
    void removePrefix(Port& port, size_t count, bool expired) {
        if (!count) return;
        port.retire(port.queue[count-1].stamp);
        port.queue.erase(port.queue.begin(), port.queue.begin()+static_cast<ptrdiff_t>(count));
        report.queued -= count;
        if (expired) report.expired += count;
    }
    auto findPort(uint32_t stream) {
        return std::find_if(ports.begin(),ports.end(),[stream](const Port& p){return p.contract.stream==stream;});
    }
    void discard() {
        ++continuity;
        report.dropped_anchors+=ports.front().queue.size();
        for (auto& port:ports) removePrefix(port,port.queue.size(),true);
    }
    void prune() {
        const auto& anchor = ports.front().queue;
        const auto earliest = anchor.empty()?watermark:std::min(watermark,anchor.front().stamp.mapped_ns);
        const auto oldest = earliest>limits.window_ns?earliest-limits.window_ns:0;
        for (size_t i=1;i<ports.size();++i) {
            auto& port = ports[i];
            const auto kept = std::lower_bound(port.queue.begin(),port.queue.end(),oldest,
                [](const Observation& o, uint64_t t){return o.stamp.mapped_ns<t;});
            removePrefix(port,static_cast<size_t>(kept-port.queue.begin()),true);
        }
    }
};

TemporalJoin::TemporalJoin(std::vector<JoinPort> schema, JoinLimits limits, ASResourceGovernor* shared)
    :TemporalJoin(std::move(schema),limits,shared,ClockDomains{}) {}
TemporalJoin::TemporalJoin(std::vector<JoinPort> schema,JoinLimits limits,ASResourceGovernor* shared,
                           const ClockDomains& clocks)
    :state_(std::make_unique<State>(limits)) {
    if (schema.size()<2 || schema.size()>16 || !limits.capacity_per_port || limits.capacity_per_port>64 ||
        !limits.reference_clock_id || !limits.window_ns || limits.window_ns>1'000'000'000 ||
        limits.max_age_ns<limits.window_ns || limits.max_age_ns>60'000'000'000)
        throw std::invalid_argument("invalid temporal join limits");
    auto& s=*state_;
    s.ports.reserve(schema.size());
    for (const auto& def:schema) {
        const bool nearest=def.policy==JoinPolicy::nearest_once;
        const bool linear=def.policy==JoinPolicy::linear_imu && !s.ports.empty() &&
                          def.schema.kind==Kind::imu && limits.capacity_per_port>=2;
        const bool causal=def.policy==JoinPolicy::causal_position && !s.ports.empty() &&
                          def.schema.kind==Kind::position;
        if ((!nearest && !linear && !causal) ||
            !def.stream || !clocks.contains(def.domain) || !validPort(def.schema) ||
            std::any_of(s.ports.begin(),s.ports.end(),[&](const State::Port& p){return p.contract.stream==def.stream;}))
            throw std::invalid_argument("invalid or duplicate temporal join port");
        const uint64_t period=def.nominal_rate_hz?
            (1'000'000'000ULL+def.nominal_rate_hz-1)/def.nominal_rate_hz:0;
        if (period && (period>limits.max_age_ns || limits.capacity_per_port<2))
            throw std::invalid_argument("invalid temporal reorder period or capacity");
        s.report.reorder_ports[s.ports.size()].stream=def.stream;
        s.ports.push_back({def,{}});
        s.ports.back().reorder_period=period;
        s.reorder_delay=std::max(s.reorder_delay,period);
    }
    if (shared) {
        s.permit.reset(as_resource_permit_acquire(shared,AS_RESOURCE_WORK,
                       sizeof(Observation)*limits.capacity_per_port*s.ports.size()));
        if (!s.permit) throw std::runtime_error("temporal join budget exhausted");
    }
    for (auto& port:s.ports) port.queue.reserve(limits.capacity_per_port);
}
TemporalJoin::~TemporalJoin() = default;

JoinOffer TemporalJoin::push(const Observation& observation,const PortSchema& schema,uint32_t clock) {
    return pushImpl(observation,schema,clock,std::nullopt);
}
JoinOffer TemporalJoin::pushInContinuity(const Observation& observation,const PortSchema& schema,
                                       uint32_t clock,uint64_t expected) {
    return pushImpl(observation,schema,clock,expected);
}
JoinOffer TemporalJoin::pushInGeneration(const Observation& observation,const PortSchema& schema,
                                       uint32_t clock,uint64_t generation,std::optional<uint64_t> expected) {
    return pushImpl(observation,schema,clock,expected,generation);
}
JoinOffer TemporalJoin::pushImpl(const Observation& observation,const PortSchema& schema,uint32_t clock,
                               std::optional<uint64_t> expected,std::optional<uint64_t> generation) {
    auto& s=*state_;
    std::lock_guard<std::mutex> guard(s.mutex);
    if (expected && *expected!=s.continuity) return JoinOffer::discontinuity;
    const auto& stamp=observation.stamp;
    auto it=s.findPort(stamp.stream);
    if (it!=s.ports.end() && generation.value_or(1)!=it->generation)
        return JoinOffer::discontinuity;
    if (clock!=s.limits.reference_clock_id || it==s.ports.end() || stamp.domain!=it->contract.domain ||
        !stamp.sequence || !stamp.source_ns || !stamp.mapped_ns || stamp.mapped_ns>UINT64_MAX-s.limits.window_ns || stamp.arrival_ns<stamp.mapped_ns ||
        stamp.arrival_ns-stamp.mapped_ns>s.limits.max_age_ns || stamp.uncertainty_ns>s.limits.window_ns ||
        !samePort(schema,it->contract.schema) || !matchesPort(schema,observation.sample)) {
        ++s.report.invalid; return JoinOffer::invalid;
    }
    const auto regress=[&] { ++s.report.regressions; return JoinOffer::regression; };
    const auto late=[&] {
        ++s.report.late;
        if (it->reorder_period)
            ++s.report.reorder_ports[static_cast<size_t>(it-s.ports.begin())].late;
        return JoinOffer::late;
    };
    if (it->generation_cutover_ns &&
        (stamp.mapped_ns<=it->generation_cutover_ns ||
         stamp.mapped_ns-it->generation_cutover_ns<=stamp.uncertainty_ns)) return late();
    if (!it->reorder_period) {
        if (stamp.mapped_ns<=s.watermark) return late();
        if (stamp.sequence<=it->sequence || stamp.source_ns<=it->source_ns || stamp.mapped_ns<=it->mapped_ns)
            return regress();
        if (it->queue.size()>=s.limits.capacity_per_port) { ++s.report.full; return JoinOffer::full; }
        it->queue.push_back(observation);
        it->sequence=stamp.sequence; it->source_ns=stamp.source_ns; it->mapped_ns=stamp.mapped_ns;
    } else {
        const auto order=[](const Observation& o,uint64_t t){return o.stamp.mapped_ns<t;};
        const auto pos=std::lower_bound(it->queue.begin(),it->queue.end(),stamp.mapped_ns,order);
        if (pos!=it->queue.end() && pos->stamp.mapped_ns==stamp.mapped_ns &&
            pos->stamp.sequence==stamp.sequence && pos->stamp.source_ns==stamp.source_ns &&
            pos->stamp.uncertainty_ns==stamp.uncertainty_ns &&
            std::equal(pos->sample.values.begin(),pos->sample.values.begin()+observation.sample.size,
                       observation.sample.values.begin())) {
            ++s.report.duplicates;
            ++s.report.reorder_ports[static_cast<size_t>(it-s.ports.begin())].duplicates;
            return JoinOffer::duplicate;
        }
        if (stamp.mapped_ns<=s.watermark ||
            (stamp.mapped_ns<it->mapped_ns && it->mapped_ns-stamp.mapped_ns>it->reorder_period))
            return late();
        const auto precedes=[](const Stamp& a,const Stamp& b) {
            return a.mapped_ns<b.mapped_ns && a.source_ns<b.source_ns && a.sequence<b.sequence;
        };
        const auto& prior=pos==it->queue.begin()?it->retired:(pos-1)->stamp;
        if ((prior.mapped_ns && !precedes(prior,stamp)) ||
            (pos!=it->queue.end() && !precedes(stamp,pos->stamp))) return regress();
        if (it->queue.size()>=s.limits.capacity_per_port) { ++s.report.full; return JoinOffer::full; }
        it->queue.insert(pos,observation);
        if (stamp.mapped_ns>it->mapped_ns) {
            it->sequence=stamp.sequence; it->source_ns=stamp.source_ns; it->mapped_ns=stamp.mapped_ns;
        }
    }
    ++s.report.accepted; ++s.report.queued;
    s.report.high_water=std::max(s.report.high_water,s.report.queued);
    return JoinOffer::accepted;
}

JoinNext TemporalJoin::next(uint64_t watermark, JoinBatch& out) {
    auto& s=*state_;
    std::lock_guard<std::mutex> guard(s.mutex);
    out={};
    if (!watermark) return JoinNext::invalid_watermark;
    if (s.reorder_delay) {
        if (watermark<s.frontier) return JoinNext::invalid_watermark;
        s.frontier=watermark;
        const auto closed=watermark>s.reorder_delay?watermark-s.reorder_delay:0;
        watermark=std::max(s.watermark,closed);
    } else if (watermark<s.watermark) return JoinNext::invalid_watermark;
    s.watermark=watermark;
    auto& primary=s.ports.front();
    while (!primary.queue.empty()) {
        const auto anchor=primary.queue.front();
        const auto when=anchor.stamp.mapped_ns;
        if (watermark<when || watermark-when<s.limits.window_ns) break;
        std::array<size_t,16> chosen{};
        std::array<std::optional<JoinInterpolation>,16> derived{};
        uint64_t worst=anchor.stamp.uncertainty_ns;
        bool matched=true;
        const auto score=[&](const Stamp& clock) {
            const uint64_t skew=clock.mapped_ns>=when?clock.mapped_ns-when:when-clock.mapped_ns;
            const uint64_t errors=anchor.stamp.uncertainty_ns+clock.uncertainty_ns;
            return errors>s.limits.window_ns || skew>s.limits.window_ns-errors ? UINT64_MAX : skew+errors;
        };
        for(size_t i=1;i<s.ports.size();++i) {
            const auto& port=s.ports[i];
            const auto& queue=port.queue;
            size_t index=queue.size();
            uint64_t best=UINT64_MAX;
            if (port.contract.policy==JoinPolicy::linear_imu) {
                const auto high=std::lower_bound(queue.begin(),queue.end(),when,
                    [](const Observation& o,uint64_t t){return o.stamp.mapped_ns<t;});
                if (high!=queue.end() && high->stamp.mapped_ns<=watermark) {
                    if (high->stamp.mapped_ns==when) {
                        best=score(high->stamp);
                        index=static_cast<size_t>(high-queue.begin());
                    } else if (high!=queue.begin()) {
                        const auto lower=high-1;
                        const auto& lo=lower->stamp;
                        const auto& hi=high->stamp;
                        best=std::max(score(lo),score(hi));
                        // Don't bridge missing samples or an anchor whose true
                        // time could be outside the measured endpoints.
                        Sample value{};
                        if (best!=UINT64_MAX &&
                            interpolateImu(lower->sample,lo,high->sample,hi,port.contract.schema,
                                           when,anchor.stamp.uncertainty_ns,s.limits.window_ns,value)) {
                            index=static_cast<size_t>(lower-queue.begin());
                            derived[i]=JoinInterpolation{*high,value};
                        }
                    }
                }
            } else if (port.contract.policy==JoinPolicy::causal_position) {
                // Validate order with time uncertainty, not just center stamps.
                // Arrival may occur after the anchor; closed event-time watermark
                // still guarantees both observations were delivered.
                for (size_t n=queue.size();n>0;--n) {
                    const auto& clock=queue[n-1].stamp;
                    if (clock.mapped_ns>when ||
                        when-clock.mapped_ns<anchor.stamp.uncertainty_ns+clock.uncertainty_ns)
                        continue;
                    const auto candidate=score(clock);
                    if (candidate!=UINT64_MAX) { best=candidate; index=n-1; break; }
                }
            } else {
                for (size_t n=0;n<queue.size();++n) {
                    const auto& clock=queue[n].stamp;
                    if (clock.mapped_ns>watermark) break;
                    const auto candidate=score(clock);
                    if (candidate<best) { best=candidate; index=n; }
                }
            }
            if (index==queue.size() || best==UINT64_MAX) { matched=false; break; }
            chosen[i]=index;
            worst=std::max(worst,best);
        }
        if (matched) {
            out.anchor_ns=when; out.watermark_ns=watermark; out.reference_clock_id=s.limits.reference_clock_id;
            out.worst_bound_ns=worst; out.count=s.ports.size();
            out.interpolated=std::move(derived);
            for (size_t i=0;i<s.ports.size();++i) {
                auto& port=s.ports[i];
                const auto next=port.queue.begin()+static_cast<ptrdiff_t>(chosen[i]);
                out.observations[i]=*next;
                if (port.contract.policy==JoinPolicy::nearest_once) {
                    port.retire(next->stamp);
                    port.queue.erase(next);
                    --s.report.queued;
                }
            }
            ++s.report.joined;
            s.prune();
            return JoinNext::joined;
        }
        ++s.report.dropped_anchors;
        s.removePrefix(primary,1,false);
    }
    s.prune();
    return JoinNext::empty;
}

JoinStats TemporalJoin::stats() const {
    std::lock_guard<std::mutex> guard(state_->mutex);
    return state_->report;
}

void TemporalJoin::discardBuffered() {
    auto& s=*state_;
    std::lock_guard<std::mutex> guard(s.mutex);
    s.discard();
}

std::optional<uint64_t> TemporalJoin::sourceGeneration(uint32_t stream) const {
    auto& s=*state_;
    std::lock_guard<std::mutex> guard(s.mutex);
    const auto it=s.findPort(stream);
    return it==s.ports.end()?std::nullopt:std::optional<uint64_t>(it->generation);
}

std::optional<uint64_t> TemporalJoin::restartSource(uint32_t stream,uint32_t domain,uint64_t generation,
                                                   uint32_t reference,uint64_t cutover) {
    auto& s=*state_;
    std::lock_guard<std::mutex> guard(s.mutex);
    const auto it=s.findPort(stream);
    if (it==s.ports.end() || it->contract.domain!=domain || it->generation!=generation ||
        it->generation==UINT64_MAX || s.continuity==UINT64_MAX || reference!=s.limits.reference_clock_id ||
        !cutover || cutover<s.watermark || cutover<it->mapped_ns ||
        cutover>=UINT64_MAX-s.limits.window_ns)
        return std::nullopt;
    s.discard();
    s.watermark=cutover;
    s.frontier=std::max(s.frontier,cutover);
    it->generation_cutover_ns=cutover;
    it->sequence=it->source_ns=it->mapped_ns=0;
    it->retired={};
    return ++it->generation;
}

bool TemporalJoin::discardForSource(uint32_t stream,uint64_t generation,uint64_t expected) {
    auto& s=*state_;
    std::lock_guard<std::mutex> guard(s.mutex);
    const auto it=s.findPort(stream);
    if (it==s.ports.end() || it->generation!=generation || s.continuity!=expected) return false;
    s.discard();
    return true;
}

uint64_t TemporalJoin::continuity() const {
    std::lock_guard<std::mutex> lock(state_->mutex);
    return state_->continuity;
}

TemporalBusIngress::TemporalBusIngress(ASBus* bus,TemporalJoin& join,JoinPort port,
    uint32_t wire_kind,size_t max_payload,ClockMap map,Decoder decode)
    :join_(join),port_(port),wire_kind_(wire_kind),max_payload_(max_payload),
     map_(std::move(map)),decode_(std::move(decode)) {
    if (!bus || !validPort(port.schema) || !max_payload || max_payload>8u*1024*1024 || !map_ || !decode_)
        throw std::invalid_argument("invalid temporal bus ingress");
    const auto generation=join.sourceGeneration(port.stream);
    if (!generation) throw std::invalid_argument("temporal join stream unavailable");
    source_generation_=*generation;
    // Only the initial epoch can consume retained packets. A new
    // connection has no authority over bytes queued before it bound.
    subscription_.reset(as_bus_subscribe(bus,port.stream,source_generation_!=1));
    if (!subscription_) throw std::invalid_argument("temporal bus stream unavailable");
}

BusIngressResult TemporalBusIngress::poll(uint64_t arrival) {
    if (join_.sourceGeneration(port_.stream)!=source_generation_) {
        pending_.reset();
        return BusIngressResult::discontinuity;
    }
    const auto continuity=pending_?pending_->continuity:join_.continuity();
    const auto bad=[&](BusIngressResult result){
        pending_.reset();
        return join_.discardForSource(port_.stream,source_generation_,continuity)
            ?result:BusIngressResult::discontinuity;
    };
    if (!arrival) return bad(BusIngressResult::invalid);
    if (!pending_) {
        ASBusLease* raw=nullptr;
        uint64_t missed=0;
        const auto status=as_bus_acquire(subscription_.get(),&raw,&missed);
        if (status==ASBUS_EMPTY) return BusIngressResult::empty;
        if (status==ASBUS_CLOSED) return bad(BusIngressResult::closed);
        if (status==ASBUS_LIMIT_REACHED || status==ASBUS_BUSY) return BusIngressResult::full;
        if (status!=ASBUS_OK) return bad(BusIngressResult::invalid);
        std::unique_ptr<ASBusLease,decltype(&as_bus_release)> lease(raw,as_bus_release);
        ASBusHeader header{};
        size_t bytes=0;
        const void* data=as_bus_lease_data(lease.get(),&bytes,&header);
        if (missed || (header.quality_flags & ASBUS_QUALITY_UPSTREAM_GAP))
            return bad(BusIngressResult::discontinuity);
        constexpr auto untrusted=ASBUS_QUALITY_SIMULATED | ASBUS_QUALITY_CLOCK_ESTIMATED |
                                 ASBUS_QUALITY_LOW_CONFIDENCE | ASBUS_QUALITY_STALE;
        if (!header.sequence || !header.timestamp_ns || header.kind!=wire_kind_ ||
            header.stream_id!=port_.stream || header.clock_domain!=port_.domain ||
            !(header.quality_flags & ASBUS_QUALITY_VALID) || (header.quality_flags & untrusted) ||
            !data || bytes>max_payload_) return bad(BusIngressResult::invalid);
        try {
            const auto clock=map_(header);
            Sample sample{};
            if (!clock || !decode_(header,data,bytes,sample)) return bad(BusIngressResult::invalid);
            pending_=Pending{{{header.stream_id,header.clock_domain,header.sequence,header.timestamp_ns,
                               clock->mapped_ns,arrival,clock->uncertainty_ns},sample},clock->reference_clock_id,continuity};
        } catch (...) { return bad(BusIngressResult::invalid); }
    }
    const auto result=join_.pushInGeneration(pending_->ob,port_.schema,pending_->reference,
                                             source_generation_,pending_->continuity);
    if (result==JoinOffer::full) return BusIngressResult::full;
    pending_.reset();
    switch(result) {
        case JoinOffer::accepted: return BusIngressResult::accepted;
        case JoinOffer::discontinuity: return BusIngressResult::discontinuity;
        case JoinOffer::late:
            return port_.nominal_rate_hz?BusIngressResult::late:bad(BusIngressResult::late);
        case JoinOffer::duplicate: return BusIngressResult::duplicate;
        case JoinOffer::regression: return bad(BusIngressResult::regression);
        default: return bad(BusIngressResult::invalid);
    }
}

bool decodeHeadBusSample(const ASBusHeader& header,const void* data,size_t bytes,Sample& out) noexcept {
    double seconds=0,y=0,p=0,r=0;
    if (header.kind!=AS_HEAD_WIRE_KIND || !as_head_wire_unpack(data,bytes,&seconds,&y,&p,&r)) return false;
    const auto wire_ns=static_cast<long double>(seconds)*1'000'000'000.L;
    if (std::fabs(wire_ns-static_cast<long double>(header.timestamp_ns))>1.L) return false;
    out={Kind::head,3,{y,p,r}};
    return true;
}
} // namespace aerospatial


extern "C" int as_imu_bracket_v1(const ASIMUBracketEndpointV1 *low,const ASIMUBracketEndpointV1 *high,
                                 const ASIMUBracketTargetV1 *target,double *out,size_t capacity) {
    return as_imu_bracket_with_clock_domains_v1(low,high,target,out,capacity,nullptr,0);
}
extern "C" int as_imu_bracket_with_clock_domains_v1(
    const ASIMUBracketEndpointV1 *low,const ASIMUBracketEndpointV1 *high,
    const ASIMUBracketTargetV1 *target,double *out,size_t capacity,
    const uint32_t *ids,size_t count) {
    using namespace aerospatial;
    ClockDomains clocks;
    if (!clocks.add(ids,count)) return AS_GRAPH_INVALID_V1;
    if (!low || !high || !target || !out || capacity<6) return AS_GRAPH_INVALID_V1;
    const auto schema=[](const ASGraphPortV1& p) {
        return PortSchema{static_cast<Kind>(p.kind),p.components,static_cast<SignalUnit>(p.unit),
                          p.frame_id,p.version};
    };
    const auto port=schema(low->port);
    if (port.kind!=Kind::imu || !validPort(port) || !samePort(port,schema(high->port)))
        return AS_GRAPH_INVALID_V1;
    const auto sample=[&](const ASIMUBracketEndpointV1& e) {
        Sample v{};
        v.kind=port.kind;
        v.size=port.components;
        std::copy_n(e.values,6,v.values.begin());
        return v;
    };
    const auto stamp=[](const ASGraphStampV1& v) {
        return Stamp{v.stream,v.domain,v.sequence,v.source_ns,v.mapped_ns,v.arrival_ns,v.uncertainty_ns};
    };
    const auto a=sample(*low),b=sample(*high);
    if (!matchesPort(port,a) || !matchesPort(port,b)) return AS_GRAPH_INVALID_V1;
    if (!target->reference_clock_id || low->reference_clock_id!=target->reference_clock_id ||
        high->reference_clock_id!=target->reference_clock_id || !low->stamp.stream ||
        !clocks.contains(low->stamp.domain) ||
        target->watermark_ns<target->mapped_ns ||
        target->watermark_ns-target->mapped_ns<target->window_ns ||
        high->stamp.mapped_ns>target->watermark_ns)
        return AS_GRAPH_CLOCK_V1;
    Sample derived{};
    if (!interpolateImu(a,stamp(low->stamp),b,stamp(high->stamp),port,target->mapped_ns,
                        target->uncertainty_ns,target->window_ns,derived))
        return AS_GRAPH_CLOCK_V1;
    std::copy_n(derived.values.begin(),6,out);
    return AS_GRAPH_OK_V1;
}
