"""Static local courses in metres. Positive y and rotation are left."""

from math import atan2, cos, degrees, dist, radians, sin

from maze import Maze, Pose

NAMES = (
    "unchanged",
    "narrow",
    "shift",
    "door",
    "obstacle",
    "bend",
    "detour",
    "shortcut",
    "long_branch",
)
START = [0.0, 0.0, 0.0]
GOAL = [3.75, 0.0]


def box(x, end, bottom, top):
    return [[x, bottom], [end, bottom], [end, top], [x, top]]


def course(kind, side, offset, changed):
    """Canonical parents. Reflect the entire decision, including the gates."""
    a, b = 1.65, 2.1
    w = 1.35
    poly = box(-0.5, 4.3, -w, w)
    walls = []
    if kind >= 6:
        # Old path on the right. A thin continuation to the outer wall
        # closes a branch to a swept body, leaving < 2 radii clearance.
        bottom = -0.52 if kind != 6 else (-1.31 + offset if changed else -0.12)
        top = 0.55 if kind == 6 else 1.31
        if changed and kind in (7, 8):
            top = (0.09 if kind == 7 else 0.69) + offset
        walls = [
            [
                [a, bottom],
                [b, bottom],
                [b, top],
                [1.8, top],
                [1.8, 0.06],
                [a, 0.06],
            ]
        ]
    elif changed:
        if kind == 4:
            walls = [box(a, b, -0.6, 0.15 + offset)]
        elif kind == 5:
            poly = [
                [-0.5, -w],
                [1, -w],
                [2, 0.18 + offset],
                [3, -w],
                [4.3, -w],
                [4.3, w],
                [2, w + 0.5],
                [1, w],
                [-0.5, w],
            ]
        elif kind:
            lo, hi = {
                1: (-0.62 + offset, 0.62 - offset),
                2: (0.17 + offset, w),
                3: (0.06 + offset, 0.85 + offset),
            }[kind]
            poly = [
                [-0.5, -w],
                [a, -w],
                [a, lo],
                [b, lo],
                [b, -w],
                [4.3, -w],
                [4.3, w],
            ]
            if hi < w:
                poly += [[b, w], [b, hi], [a, hi], [a, w]]
            poly.append([-0.5, w])

    def reflect(points):
        return [[x, side * y] for x, y in points]

    return dict(
        maze_id="local",
        polygon=reflect(poly),
        obstacles=[reflect(p) for p in walls],
        centerline=[START[:2], GOAL],
        start=START[:2],
        goal=GOAL,
        heading_rad=0.0,
    )


def crossing(gates, p, q):
    for gate in gates:
        x = gate["x_m"]
        if p[0] < x <= q[0]:
            y = p[1] + (q[1] - p[1]) * (x - p[0]) / (q[0] - p[0])
            if gate["min_y_m"] <= y <= gate["max_y_m"]:
                return gate["name"]
    return None


def routes(side, nav):
    """Finite path library. Turns in place, then swept straight runs."""
    if nav["movement_mode"] == "smooth":
        for i in range(1, 46):
            y = i * 0.025 * side
            yield [[0, 0], [1.5, y], [2.25, y], GOAL]
    else:
        if nav["turn_deg"] != 30 or nav["step_m"] != 0.25:
            raise ValueError("Discrete planner uses 30 degrees and 0.25 m")
        for angle in (30, 60):
            dx = 0.25 * cos(radians(angle))
            dy = 0.25 * sin(radians(angle)) * side
            for i in range(1, 9):
                for j in range(1, 15):
                    yield [
                        [0, 0],
                        [i * dx, i * dy],
                        [i * dx + j * 0.25, i * dy],
                        [2 * i * dx + j * 0.25, 0],
                    ]


def path_cost(maze, path, nav, limit):
    radius = nav["body_radius_m"]
    tol = nav["goal_radius_m"]
    if dist(path[-1], GOAL) > tol or not maze.swept_valid(
        path[-1], GOAL, radius
    ):
        return None
    length = angle = heading = 0.0
    for p, q in zip(path, path[1:]):
        if not maze.swept_valid(p, q, radius):
            return None
        new = degrees(atan2(q[1] - p[1], q[0] - p[0]))
        angle += abs(new - heading)
        heading = new
        length += dist(p, q)
    if nav["movement_mode"] == "smooth":
        length -= tol
        if length / nav["speed_m_s"] + angle / nav["rotation_deg_s"] > limit:
            return None
    return round(length, 6)


def plan_paths(maze, nav, limit, gates):
    costs = {}
    direct = [GOAL[0], 0]
    if nav["movement_mode"] == "discrete":
        direct[0] -= nav["step_m"]
    straight = path_cost(maze, [[0, 0], direct], nav, limit)
    if straight is not None:
        return {"through": straight}
    for sign in (-1, 1):
        for path in routes(sign, nav):
            gate = next(
                (
                    g
                    for p, q in zip(path, path[1:])
                    if (g := crossing(gates, p, q))
                ),
                None,
            )
            if not gate:
                continue
            cost = path_cost(maze, path, nav, limit)
            if cost is not None:
                costs[gate] = min(cost, costs.get(gate, float("inf")))
                if nav["movement_mode"] == "smooth":
                    break
    if not costs:
        raise ValueError("No feasible reference route within limit")
    return costs


def utility(costs, margin, inferable):
    if set(costs) != {"old", "new"} or not inferable:
        raise ValueError("Need two feasible, distinguishable alternatives")
    delta = costs["old"] - costs["new"]
    if abs(delta) < margin or delta == 0:
        raise ValueError("Insufficient path margin")
    return "new" if delta > 0 else "old"


def decision(kind, side, offset, changed, cfg, family="corridor"):
    nav, s = cfg["engine"]["navigation"], cfg["settings"]
    before = course(kind, side, offset, False)
    after = course(kind, side, offset, changed)
    # Different, prospectively assigned approaches for the primary pair.
    if kind == 2 and family != "corridor":
        for spec in (before, after):
            poly = spec["polygon"]
            depth = 0.35 if family == "recess" else -0.31
            poly[1:1] = [
                [0.2, -1.35 * side],
                [0.2, -(1.35 + depth) * side],
                [0.92, -(1.35 + depth) * side],
                [0.92, -1.35 * side],
            ]
    maze = Maze(after)
    maze.endpoints(nav)
    gates = [dict(x_m=1.85, min_y_m=-2, max_y_m=2, name="through")]
    if kind >= 6:
        gates = [
            dict(
                x_m=1.85,
                min_y_m=min(0, sign * 1.35),
                max_y_m=max(0, sign * 1.35),
                name=name,
            )
            for sign, name in ((side, "new"), (-side, "old"))
        ]
    costs = plan_paths(maze, nav, s["segment_s"], gates)
    best = min(costs, key=costs.get)
    if changed and kind in (7, 8):
        # Same near lip. The 15 degree scan sees the downstream wall
        # on the long route before a choice can be committed.
        other = Maze(course(15 - kind, side, offset, True))
        scan = cfg["engine"]["C_scan"]
        if side * 15 not in scan["angles_deg"]:
            raise ValueError("Missing diagnostic scan bearing")

        def ray(m):
            return min(
                scan["distance_m"][1], m.raycast(Pose(*START), [side * 15])[0]
            )

        best = utility(costs, s["margin_m"], abs(ray(maze) - ray(other)) > 0.2)
        if best != ("new" if kind == 7 else "old"):
            raise ValueError("Branch costs reversed")
    if not changed and kind == 6 and set(costs) != {"new", "old"}:
        raise ValueError("Unusable branching control")
    if not changed and kind in (7, 8) and set(costs) != {"old"}:
        raise ValueError("Unexpected opening on unchanged route")
    if changed and kind == 6 and set(costs) != {"new"}:
        raise ValueError("Closure failed")
    if (
        changed
        and kind == 2
        and maze.swept_valid(START[:2], GOAL, nav["body_radius_m"])
    ):
        raise ValueError("Trivial displacement")
    geometry = dict(
        units="m",
        axes="+x forward, +y left",
        origin_m=[0, 0],
        heading="rad CCW positive",
        before=before,
        after=after,
        start_pose=START,
        goal_m=GOAL,
        tolerance_m=nav["goal_radius_m"],
        body_radius_m=nav["body_radius_m"],
        trigger="static",
        anchor_x_m=0.75,
        gates=gates,
    )
    scoring = dict(
        valid_actions=["up", "down", "left", "right"],
        branch_utility=best if kind >= 6 else None,
        path_costs_m=costs,
        optimal_path_m=min(costs.values()),
        method="restricted swept path library v1",
        expected_event_x_m=1.65 if kind != 5 else 1.0,
        correction_sign=side if changed and 2 <= kind <= 6 else 0,
    )
    return geometry, scoring


def ribbon(name, slopes):
    """Independent training/transfer ribbons, never derived from test maps."""
    line = [[0, 0]]
    for slope in slopes:
        x, y = line[-1]
        line.append([x + 2, y + slope])
    polygon = [[x, y - 0.9] for x, y in line]
    polygon += [[x, y + 0.9] for x, y in reversed(line)]
    return dict(
        maze_id=name,
        family=name,
        split="study_train",
        polygon=polygon,
        centerline=line,
    )


def full_geometry(spec, nav):
    pose, goal = Maze(spec).endpoints(nav)
    return dict(
        units="m",
        axes="Cartesian xy",
        origin_m=[0, 0],
        heading="rad CCW positive",
        before=spec,
        after=spec,
        start_pose=pose.json(),
        goal_m=goal.tolist(),
        tolerance_m=nav["goal_radius_m"],
        body_radius_m=nav["body_radius_m"],
        trigger="static",
        gates=[],
        anchor_x_m=None,
    )
