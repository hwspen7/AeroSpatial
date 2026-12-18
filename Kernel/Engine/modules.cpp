#include "modules.hpp"
#include <cmath>
namespace aerospatial {
namespace {
Sample poseSample(ASPose3 p) {
    auto t=p.translation_m;
    auto q=p.rotation;
    return {Kind::pose,7,{t.x,t.y,t.z,q.w,q.x,q.y,q.z}};
}
struct Filter {
    std::unique_ptr<ASFusion,decltype(&as_fusion_destroy)> handle{nullptr,as_fusion_destroy};
    uint32_t imu = 0, position = 0;
};
}
Module fusion(std::string name, FusionConfig config) {
    auto f = std::make_shared<Filter>();
    Module node{std::move(name),{},[f,config](const Inputs& in, Sample& result) {
        const auto& t = in.source.stamp;
        const auto& s = in.source.sample;
        const auto& v = s.values;
        const auto time = t.mapped_ns * 1e-9;
        ASStatus status = AS_INVALID_ARGUMENT;
        if (s.kind == Kind::imu) {
            if (f->imu && f->imu != t.stream) return false;
            f->imu = t.stream;
            status = as_fusion_imu(f->handle.get(),t.sequence,time,{v[0],v[1],v[2]},{v[3],v[4],v[5]});
        } else if (s.kind == Kind::position) {
            if (f->position && f->position != t.stream) return false;
            f->position = t.stream;
            status = as_fusion_position(f->handle.get(),t.sequence,time,{v[0],v[1],v[2]},v[3],config.maximum_nis);
        }
        ASInertialState state{};
        ASFusionReport report{};
        if (status != AS_OK || !as_fusion_snapshot(f->handle.get(),&state,&report) || !report.healthy)
            return false;
        result = poseSample({state.position_m,state.body_to_enu});
        return true;
    }};
    node.start = [f,config] {
        f->imu = f->position = 0;
        if (!std::isfinite(config.maximum_nis) || config.maximum_nis <= 0) return false;
        f->handle.reset(as_fusion_create(config.time_seconds,config.origin,config.deviations.data(),config.noise));
        return bool(f->handle);
    };
    node.stop = [f]{ f->handle.reset(); };
    return node;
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
Module direction(std::string name, ASVector3 target) {
    return {std::move(name),{},[target](const Inputs& in,Sample& out){
        if (in.source.sample.kind != Kind::head) return false;
        const auto& v = in.source.sample.values;
        ASQuaternion q{},inverse{};
        ASVector3 local{};
        // Listener axes: forward, left, up.
        if (as_euler_to_quaternion(90-v[0],-v[1],v[2],&q)!=AS_OK ||
            as_quaternion_inverse(q,&inverse)!=AS_OK || as_rotate_vector(inverse,target,&local)!=AS_OK)
            return false;
        const double h = std::hypot(local.x,local.y), distance = std::hypot(h,local.z);
        if (distance < 1e-6) return false;
        const double degrees = 180.0/std::acos(-1.0);
        out = {Kind::cue,3,{std::atan2(-local.y,local.x)*degrees,
                            std::atan2(local.z,h)*degrees,distance}};
        return true;
    }};
}
} // namespace aerospatial
