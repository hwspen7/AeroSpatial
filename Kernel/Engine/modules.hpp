#pragma once
#include "engine.hpp"
#include "aerospatial_fusion.h"

namespace aerospatial {
struct FusionConfig {
    double time_seconds;
    ASPose3 origin;
    std::array<double,5> deviations;
    ASInertialNoise noise;
    double maximum_nis = 11.3449;
};
// All events use the same externally calibrated monotonic reference, in ENU.
// IMU: body specific force xyz, gyro xyz. Position: east,north,up,sigma.
// Pose output: east,north,up,w,x,y,z.
Module fusion(std::string name, FusionConfig config);
// Static child-to-parent extrinsic applied after a pose node.
Module transform(std::string name, std::string pose, ASPose3 child);
// Head sample in degrees: world yaw clockwise from north, pitch up, roll.
// Returns listener-relative azimuth, elevation in degrees and distance in meters.
Module direction(std::string name, ASVector3 target_enu);
bool directionValue(const double head_ypr[3], ASVector3 target_enu, Sample& output);
enum class BackendChoice { primary, cpu_fallback, unavailable, incompatible };
struct BackendSelection {
    BackendChoice choice{};
    std::optional<Module> module{};
};
// Select before attaching or starting the graph. Runtime output failures
// never trigger automatic device switching or duplicate state mutation.
BackendSelection selectBackend(Module preferred, Module cpu);
} // namespace aerospatial
