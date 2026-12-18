"""Explicit local ROS 2 integration test with synthetic measurements and two nodes."""
import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy

from aerospatial_tools.ros2_bridge import ROSPosePublisher
from aerospatial_tools.sdk_contract import VerifiedPose


def main():
    rclpy.init()
    tx = rclpy.create_node('aerospatial_fixture_source')
    rx = rclpy.create_node('aerospatial_fixture_observer')
    try:
        topic = '/aerospatial/test/observed_pose'
        bridge = ROSPosePublisher(tx, topic=topic, depth=4)
        received = []
        qos = QoSProfile(depth=4, reliability=ReliabilityPolicy.RELIABLE,
                         durability=DurabilityPolicy.VOLATILE)
        rx.create_subscription(PoseStamped, topic, received.append, qos)
        deadline = time.monotonic() + 15
        while tx.count_subscribers(topic) == 0 or rx.count_publishers(topic) == 0:
            if time.monotonic() > deadline:
                raise RuntimeError('discovery timeout')
            rclpy.spin_once(rx, timeout_sec=.05)
        stamp = 1700000000123000000
        while not received and time.monotonic() < deadline:
            bridge.publish(VerifiedPose('map', stamp, (1, 2, 3), (0, 0, 0, 1), 7, True))
            rclpy.spin_once(rx, timeout_sec=.1)
        if not received:
            raise RuntimeError('no compatible subscriber received the pose')
        value = received[0]
        p, q, t = value.pose.position, value.pose.orientation, value.header.stamp
        if ((p.x, p.y, p.z, q.x, q.y, q.z, q.w) != (1, 2, 3, 0, 0, 0, 1)
                or value.header.frame_id != 'map' or t.sec*10**9+t.nanosec != stamp):
            raise RuntimeError('pose or timestamp mismatch')
        print('ROS 2 PoseStamped local reliable delivery verified')
    finally:
        tx.destroy_node()
        rx.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
