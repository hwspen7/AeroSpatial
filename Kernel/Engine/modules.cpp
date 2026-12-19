#include "modules.hpp"
#include <algorithm>
#include <utility>
#include <cmath>
namespace aerospatial {
namespace {
Sample poseSample(ASPose3 p) {
    auto t=p.translation_m;
    auto q=p.rotation;
    return {Kind::pose,7,{t.x,t.y,t.z,q.w,q.x,q.y,q.z}};
}
struct Filter final : Transaction {
    std::unique_ptr<ASFusion,decltype(&as_fusion_destroy)> handle{nullptr,as_fusion_destroy};
    decltype(handle) candidate{nullptr,as_fusion_destroy};
    uint32_t imu = 0, position = 0, next_imu = 0, next_position = 0;
    uint64_t committed_time = 0, next_time = 0;
    void finish(bool commit) noexcept override {
        if (commit) {
            handle.swap(candidate);
            imu=next_imu; position=next_position; committed_time=next_time;
        }
        candidate.reset();
    }
    uint64_t epoch() const noexcept override { return next_time; }
};
}
Module fusion(std::string name, FusionConfig config) {
    Module descriptor{};
    descriptor.name=std::move(name);
    descriptor.bind=[config](Module& node) {
        auto f = std::make_shared<Filter>();
        node.transaction=f;
        node.process=[f,config](const Inputs& in, Sample& result) {
            const auto& t = in.source.stamp;
            const auto& s = in.source.sample;
            const auto& v = s.values;
            const auto time = t.mapped_ns * 1e-9;
            f->candidate.reset(as_fusion_clone(f->handle.get()));
            if (!f->candidate) return false;
            f->next_imu=f->imu; f->next_position=f->position; f->next_time=f->committed_time;
            ASStatus status = AS_INVALID_ARGUMENT;
            if (s.kind == Kind::imu) {
                if (f->imu && f->imu != t.stream) return false;
                f->next_imu = t.stream; f->next_time=t.mapped_ns;
                status = as_fusion_imu(f->candidate.get(),t.sequence,time,{v[0],v[1],v[2]},{v[3],v[4],v[5]});
            } else if (s.kind == Kind::position) {
                if (f->position && f->position != t.stream) return false;
                f->next_position = t.stream;
                status = as_fusion_position_timed(f->candidate.get(),t.sequence,time,{v[0],v[1],v[2]},v[3],config.maximum_nis);
            }
            ASInertialState state{};
            ASFusionReport report{};
            if (status != AS_OK || !as_fusion_snapshot(f->candidate.get(),&state,&report) || !report.healthy)
                return false;
            result = poseSample({state.position_m,state.body_to_enu});
            return true;
        };
        node.start = [f,config] {
            f->imu = f->position = 0; f->committed_time=0;
            if (!std::isfinite(config.maximum_nis) || config.maximum_nis <= 0) return false;
            f->handle.reset(as_fusion_create(config.time_seconds,config.origin,config.deviations.data(),config.noise));
            return bool(f->handle);
        };
        node.stop = [f]{ f->handle.reset(); };
    };
    descriptor.bind(descriptor);
    return descriptor;
}
Module transform(std::string name,std::string parent,ASPose3 child) {
    return {std::move(name),{std::move(parent)},[child](const Inputs& in,Sample& out){
        if (in.count != 1 || in.parents[0]->kind != Kind::pose) return false;
        const auto& v = in.parents[0]->values;
        ASPose3 target{};
        if (as_pose_compose({{v[0],v[1],v[2]},{v[3],v[4],v[5],v[6]}},child,&target) != AS_OK)
            return false;
        out = poseSample(target);
        return true;
    }};
}
bool directionValue(const double v[3], ASVector3 target, Sample& out) {
    if (!std::isfinite(v[0]) || !std::isfinite(v[1]) || !std::isfinite(v[2])) return false;
    ASQuaternion q{},inverse{};
    ASVector3 local{};
    // Listener axes: forward, left, up.
    if (as_euler_to_quaternion(90-v[0],-v[1],v[2],&q)!=AS_OK ||
        as_quaternion_inverse(q,&inverse)!=AS_OK || as_rotate_vector(inverse,target,&local)!=AS_OK)
        return false;
    const double h = std::hypot(local.x,local.y), distance = std::hypot(h,local.z);
    if (!std::isfinite(distance) || distance < 1e-6) return false;
    const double degrees = 180.0/std::acos(-1.0);
    out = {Kind::cue,3,{std::atan2(-local.y,local.x)*degrees,
                        std::atan2(local.z,h)*degrees,distance}};
    return true;
}
Module direction(std::string name, ASVector3 target) {
    return {std::move(name),{},[target](const Inputs& in,Sample& out){
        return in.source.sample.kind == Kind::head
            && directionValue(in.source.sample.values.data(),target,out);
    }};
}
BackendSelection selectBackend(Module preferred, Module cpu) {
    const auto same = [](const std::optional<PortSchema>& a, const std::optional<PortSchema>& b) {
        return bool(a)==bool(b) && (!a || samePort(*a,*b));
    };
    if (!preferred.process || !cpu.process || cpu.backend!=Backend::cpu ||
        preferred.backend<Backend::cpu || preferred.backend>Backend::npu ||
        preferred.abi!=cpu.abi || preferred.name!=cpu.name || preferred.parents!=cpu.parents ||
        preferred.streams!=cpu.streams || !same(preferred.source_port,cpu.source_port) ||
        !same(preferred.output_port,cpu.output_port) ||
        preferred.parent_ports.size()!=cpu.parent_ports.size() ||
        !std::equal(preferred.parent_ports.begin(),preferred.parent_ports.end(),cpu.parent_ports.begin(),samePort))
        return {BackendChoice::incompatible,{}};
    const auto available=[](const Module& m) {
        if (!m.available) return m.backend==Backend::cpu;
        try { return m.available(m.backend); }
        catch (...) { return false; } // A failed probe must not run the backend.
    };
    if (available(preferred)) return {BackendChoice::primary,std::move(preferred)};
    if (!available(cpu)) return {BackendChoice::unavailable,{}};
    return {BackendChoice::cpu_fallback,std::move(cpu)};
}
} // namespace aerospatial
