"""Record actual polling timestamps, including stationary samples."""

import math


class TrajectoryRecorder:
    def __init__(self, recorder, config):
        self.recorder = recorder
        self.interval_ns = round(1e9 / config["pose_rate_hz"])
        self.last_ns = None
        self.last_pose = None

    def sample(
        self,
        pose,
        maze,
        now,
        revision,
        geometry_revision,
        held=(),
        force=False,
        movement="smooth",
    ):
        if (
            not force
            and self.last_ns is not None
            and now - self.last_ns < self.interval_ns
        ):
            return
        dt = None if self.last_ns is None else (now - self.last_ns) / 1e9
        speed = rotation = None
        if movement == "smooth" and dt and self.last_pose:
            speed = (
                math.hypot(pose.x - self.last_pose.x, pose.y - self.last_pose.y)
                / dt
            )
            delta = pose.heading - self.last_pose.heading
            rotation = math.atan2(math.sin(delta), math.cos(delta)) / dt
        ranges = maze.raycast(pose, [90, 0, -90])
        ranges = [float(d) if math.isfinite(d) else None for d in ranges]
        self.recorder.record(
            "pose",
            "pose",
            monotonic_ns=now,
            x_m=pose.x,
            y_m=pose.y,
            heading_rad=pose.heading,
            map_id=maze.id,
            pose_revision=revision,
            geometry_revision=geometry_revision,
            dt_s=dt,
            actual_speed_m_s=speed,
            actual_rotation_rad_s=rotation,
            translation_command=int("up" in held) - int("down" in held),
            turn_command=int("left" in held) - int("right" in held),
            left_range_m=ranges[0],
            front_range_m=ranges[1],
            right_range_m=ranges[2],
            movement_mode=movement,
        )
        self.last_ns, self.last_pose = now, pose
