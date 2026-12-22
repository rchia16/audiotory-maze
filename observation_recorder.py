"""Capture exact inputs to encoders without changing their ray results."""

import math

import numpy as np


class RayTrace:
    def __init__(self, ray, sample, pose=None, map_id=None):
        self.ray = ray
        self.sample = sample
        self.pose = pose
        self.map_id = map_id
        self.rows = []

    def __call__(self, angles):
        ranges = self.ray(angles)
        for angle, distance in zip(angles, ranges):
            distance = float(distance)
            hit = math.isfinite(distance)
            endpoint = None
            if hit and self.pose is not None:
                x, y, heading = self.pose
                th = heading + np.deg2rad(angle)
                endpoint = [
                    float(x + distance * np.cos(th)),
                    float(y + distance * np.sin(th)),
                ]
            self.rows.append(
                dict(
                    ray_index=len(self.rows),
                    azimuth_deg=float(angle),
                    range_m=distance if hit else None,
                    hit=hit,
                    endpoint_m=endpoint,
                )
            )
        return ranges


def locate_rays(rows, pose):
    """Attach world endpoints without rerunning raycasts."""
    x, y, heading = pose
    for row in rows:
        th = heading + math.radians(row["azimuth_deg"])
        distance = row["range_m"]
        row["world_azimuth_rad"] = th
        if distance is not None:
            row["endpoint_m"] = [
                x + distance * math.cos(th),
                y + distance * math.sin(th),
            ]
    return rows
