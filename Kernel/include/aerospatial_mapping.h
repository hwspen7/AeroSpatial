#ifndef AEROSPATIAL_MAPPING_H
#define AEROSPATIAL_MAPPING_H

#include "aerospatial_native.h"
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Bounded metric sparse spatial map with 3D voxel hashing and clock-domain guards. */
typedef struct ASSparseMap ASSparseMap;

typedef struct {
    uint64_t id;
    ASVector3 xyz_m;
    double standard_deviation_m;
    uint32_t clock_domain;
    uint64_t timestamp_ns;
} ASSparseLandmark;

typedef struct {
    uint32_t landmark_count;
    uint32_t keyframe_count;
    uint32_t occupied_cells;
    double cell_size_m;
} ASSparseMapStats;

ASSparseMap *as_sparse_map_create(uint32_t maximum_landmarks,
                                  uint32_t maximum_keyframes,
                                  double cell_size_m);
void as_sparse_map_destroy(ASSparseMap *map);
ASStatus as_sparse_map_insert_landmark(ASSparseMap *map,
                                       const ASSparseLandmark *landmark);
ASStatus as_sparse_map_insert_keyframe(ASSparseMap *map,
                                       uint64_t keyframe_id,
                                       uint64_t timestamp_ns,
                                       uint32_t clock_domain,
                                       const uint64_t *landmark_ids,
                                       size_t landmark_count);
ASStatus as_sparse_map_nearby(const ASSparseMap *map,
                              ASVector3 center_m,
                              double radius_m,
                              ASSparseLandmark *results,
                              size_t capacity,
                              size_t *count_out);
ASStatus as_sparse_map_stats(const ASSparseMap *map, ASSparseMapStats *out);

/* Bounded 6-DoF relative-pose graph and conservative metric loop-closure gate. */
typedef struct ASPoseGraph ASPoseGraph;

typedef struct {
    ASVector3 translation_m;
    ASVector3 rotation_vector_rad;
} ASPoseGraphNode;

typedef struct {
    uint32_t first_node;
    uint32_t second_node;
    ASVector3 translation_first_m;
    ASVector3 rotation_first_to_second_rad;
    double translation_std_m;
    double rotation_std_rad;
    double odometry_seconds;
} ASPoseGraphEdge;

typedef struct {
    uint32_t maximum_iterations;
    double huber_scale;
    int estimate_translation_bias;
    ASVector3 bias_seed_mps;
} ASPoseGraphOptions;

typedef struct {
    double rms_normalized_residual;
    double initial_robust_cost;
    double final_robust_cost;
    uint32_t iterations;
    int converged;
    ASVector3 translation_bias_mps;
} ASPoseGraphSolution;

typedef struct {
    uint32_t minimum_inliers;
    double minimum_inlier_ratio;
    uint32_t minimum_frame_separation;
    double maximum_time_uncertainty_ms;
} ASLoopClosurePolicy;

typedef struct {
    uint32_t first_node;
    uint32_t second_node;
    uint32_t frame_separation;
    uint32_t geometric_inliers;
    double geometric_inlier_ratio;
    ASVector3 translation_first_m;
    ASVector3 rotation_first_to_second_rad;
    double position_std_m;
    double angle_std_rad;
    double capture_time_uncertainty_ms;
} ASLoopEvidence;

ASPoseGraph *as_pose_graph_create(uint32_t maximum_nodes, uint32_t maximum_edges);
void as_pose_graph_destroy(ASPoseGraph *graph);
ASStatus as_pose_graph_add_node(ASPoseGraph *graph,
                                ASPoseGraphNode initial_pose,
                                uint32_t *node_index_out);
ASStatus as_pose_graph_add_edge(ASPoseGraph *graph, const ASPoseGraphEdge *edge);
ASStatus as_pose_graph_accept_loop(ASPoseGraph *graph,
                                   const ASLoopClosurePolicy *policy,
                                   const ASLoopEvidence *evidence);
ASStatus as_pose_graph_optimize(ASPoseGraph *graph,
                                const ASPoseGraphOptions *options,
                                ASPoseGraphSolution *solution_out);
ASStatus as_pose_graph_get_node(const ASPoseGraph *graph,
                                uint32_t node_index,
                                ASPoseGraphNode *pose_out);
uint32_t as_pose_graph_node_count(const ASPoseGraph *graph);
uint32_t as_pose_graph_edge_count(const ASPoseGraph *graph);

/* Metric two-view DLT triangulation with positive depth, parallax, and reprojection gates.
   Projection matrices are 3x4 row-major in a shared metric world frame. */
typedef struct {
    double maximum_reprojection_error_px;
    double minimum_parallax_deg;
} ASTriangulationPolicy;

typedef struct {
    ASVector3 xyz_m;
    uint32_t source_index;
    double parallax_deg;
    double reprojection_error_px;
} ASTriangulatedPoint;

ASStatus as_triangulate_observations(const double *first_uv,
                                     const double *second_uv,
                                     size_t count,
                                     const double projection_first[12],
                                     const double projection_second[12],
                                     const ASTriangulationPolicy *policy,
                                     ASTriangulatedPoint *results,
                                     size_t capacity,
                                     size_t *accepted_count_out);

/* 3D metric rigid registration (Kabsch SVD + deterministic RANSAC + two-pass refit).
   Transforms local_xyz into world_xyz: world = rotation_row_major * local + translation_m. */
typedef struct {
    double rotation_row_major[9];
    ASVector3 translation_m;
} ASRigidTransform;

typedef struct {
    ASRigidTransform transform;
    uint32_t inlier_count;
    double rms_error_m;
} ASRigidRegistration;

ASStatus as_fit_rigid_3d(const double *local_xyz,
                         const double *world_xyz,
                         size_t count,
                         ASRigidTransform *transform_out);
ASStatus as_register_rigid_3d(const double *local_xyz,
                              const double *world_xyz,
                              size_t count,
                              double tolerance_m,
                              uint64_t seed,
                              ASRigidRegistration *result_out,
                              uint8_t *inlier_mask_out);

/* Bias-linearized midpoint SO(3) IMU preintegration with 9x6 bias Jacobian. */
typedef struct {
    double delta_position_m[3];
    double delta_velocity_mps[3];
    double delta_rotation_rad[3];
    double jacobian_bias[54]; /* Row-major 9x6 Jacobian wrt [ba(3), bg(3)]. */
    double duration_s;
    uint32_t sample_count;
} ASImuPreintegration;

ASStatus as_imu_preintegrate(const int64_t *timestamps_ns,
                             const double *imu_samples,
                             size_t count,
                             int64_t start_ns,
                             int64_t end_ns,
                             const double bias[6],
                             ASImuPreintegration *out);

/* Visual spatial grid coverage and parallax support gate for matched 2D features. */
typedef struct {
    uint32_t image_width;
    uint32_t image_height;
    uint32_t grid_columns;
    uint32_t grid_rows;
    uint32_t minimum_inliers;
    uint32_t minimum_cells;
} ASVisualSupportPolicy;

typedef struct {
    uint32_t inlier_count;
    uint32_t occupied_cells_first;
    uint32_t occupied_cells_second;
    uint32_t occupied_cells;
    double median_parallax_px;
    int acceptable;
} ASVisualSupportReport;

ASStatus as_visual_spatial_support(const double *first_uv,
                                   const double *second_uv,
                                   const uint8_t *inlier_mask,
                                   size_t count,
                                   const ASVisualSupportPolicy *policy,
                                   ASVisualSupportReport *report_out);

#ifdef __cplusplus
}
#endif

#endif
