"""Trial outcomes and transparent, reproducible behaviour measures."""
import math
import time
import numpy as np
from maze import Pose, point_segment_distance

def wrap(angle):
    return (angle+math.pi)%(2*math.pi)-math.pi

class NavigationTrial:
    def __init__(self,maze,nav,start=None,goal=None):
        self.maze=maze
        self.nav=nav
        self.pose,self.goal=maze.endpoints(nav)
        if start is not None:
            self.pose=Pose(*start)
        if goal is not None:
            self.goal=np.asarray(goal,float)
        if not maze.valid([self.pose.x,self.pose.y],nav["body_radius_m"]):
            raise ValueError("Start pose not traversable")
        if not maze.valid(self.goal,nav["body_radius_m"]):
            raise ValueError("Goal not traversable")
        self.start_pose=self.pose
        self.events=[]
        self.input_events=[]
        self.timing_gaps=[]
        self.smooth=False
        self.started_ns=None
        self.ended_ns=None
        self.outcome="not_started"
    def begin(self,now=None):
        self.started_ns=time.perf_counter_ns() if now is None else now
        self.outcome="running"
    def elapsed_s(self,now=None):
        if self.started_ns is None:
            return 0.
        t=now if now is not None else (
            self.ended_ns if self.ended_ns is not None else
            time.perf_counter_ns())
        return (t-self.started_ns)/1e9
    def update(self,key,now=None):
        if self.outcome!="running":
            raise RuntimeError("Trial not running")
        now=time.perf_counter_ns() if now is None else now
        prev=self.pose
        self.pose,collision=self.maze.action(prev,key,self.nav)
        return self.record(prev, key, collision, now)

    def advance(self, held, dt, now):
        """Integrate a bounded interval; held direction is egocentric."""
        if self.outcome!="running":
            raise RuntimeError("Trial not running")
        self.smooth=True
        prev=self.pose
        v=int("up" in held)-int("down" in held)
        w=int("left" in held)-int("right" in held)
        rotation=w*math.radians(self.nav["rotation_deg_s"])*dt
        mid=prev.heading+rotation/2
        distance=v*self.nav["speed_m_s"]*dt
        target=[prev.x+distance*math.cos(mid),
                prev.y+distance*math.sin(mid)]
        blocked=bool(v and not self.maze.swept_valid(
            [prev.x,prev.y],target,self.nav["body_radius_m"]))
        if blocked:
            target=[prev.x,prev.y]
        self.pose=Pose(*target,wrap(prev.heading+rotation))
        return self.record(prev, "+".join(sorted(held)),blocked,now,
                           dt_s=dt,translation_command=v,turn_command=w)

    def record(self, prev, key, collision, now, **extra):
        step=math.hypot(self.pose.x-prev.x,self.pose.y-prev.y)
        turn=abs(wrap(self.pose.heading-prev.heading))
        rays=self.maze.raycast(self.pose,[90,0,-90])
        deviation=float(point_segment_distance(
            np.array([self.pose.x,self.pose.y]),self.maze.center[:-1],
            self.maze.center[1:]).min())
        event=dict(event="movement_tick" if extra else "action",sequence=len(self.events)+1,
                   monotonic_ns=now,elapsed_s=self.elapsed_s(now),
                   key=key,before_pose=prev.json(),after_pose=self.pose.json(),
                   collision=collision,step_m=step,
                   centreline_deviation_m=deviation,
                   abs_rotation_rad=turn,wall_clearance_m=
                   self.maze.clearance([self.pose.x,self.pose.y]),
                   left_range_m=float(rays[0]),front_range_m=float(rays[1]),
                   right_range_m=float(rays[2]),**extra)
        self.events.append(event)
        if math.hypot(self.pose.x-self.goal[0],
                      self.pose.y-self.goal[1])<=self.nav["goal_radius_m"] and self.maze.swept_valid(
                      [self.pose.x,self.pose.y],self.goal,
                      self.nav["body_radius_m"]):
            self.finish("success",now)
        return event
    def finish(self,outcome,now=None):
        if self.outcome=="running":
            self.ended_ns=time.perf_counter_ns() if now is None else now
            self.outcome=outcome
    def metrics(self):
        actions=self.events
        ts=[e["elapsed_s"] for e in actions]
        moved=sum(e["step_m"] for e in actions)
        attempted=sum(e["key"] in ("up","down") for e in actions)
        collisions=sum(e["collision"] for e in actions)
        rotations=[e for e in actions if e["key"] in ("left","right")]
        start=[self.start_pose.x,self.start_pose.y]
        straight=float(np.linalg.norm(np.asarray(start)-self.goal))
        # Goal radius makes distance-to-centre/path ratio misleading.
        lower=max(0.,straight-self.nav["goal_radius_m"])
        reference=self.maze.reference_length()
        result=dict(outcome=self.outcome,success=self.outcome=="success",
                    duration_s=self.elapsed_s(),actions=len(actions),
                    attempted_translation_steps=attempted,
                    successful_translation_steps=sum(
                        e["step_m"]>0 for e in actions),
                    collision_attempts=collisions,
                    collision_fraction=collisions/attempted if attempted else None,
                    path_length_m=moved,heading_turns=len(rotations),
                    abs_rotation_deg=math.degrees(sum(
                        e["abs_rotation_rad"] for e in actions)),
                    time_to_first_action_s=ts[0] if ts else None,
                    median_inter_action_s=float(np.median(
                        np.diff(ts))) if len(ts)>1 else None,
                    mean_speed_m_s=moved/self.elapsed_s()
                    if self.elapsed_s()>0 else None,
                    straight_line_lower_bound_efficiency=min(1.,lower/moved)
                    if moved>0 and self.outcome=="success" else None,
                    mean_centreline_deviation_m=sum(
                        e["step_m"]*e["centreline_deviation_m"] for e in actions
                    )/moved if moved else None,
                    centreline_reference_length_m=reference,
                    path_over_centreline=moved/reference if reference else None,
                    final_goal_distance_m=float(np.linalg.norm(
                        [self.pose.x-self.goal[0],self.pose.y-self.goal[1]])),
                    min_wall_clearance_m=min([self.maze.clearance(start)]+[
                        e["wall_clearance_m"] for e in actions]))

        result["movement_mode"]="smooth" if self.smooth else "discrete"
        if self.smooth:
            active=sum(e["dt_s"] for e in actions)
            trans=sum(e["dt_s"] for e in actions if e["translation_command"])
            blocked=sum(e["dt_s"] for e in actions if e["collision"])
            starts=sum(e["collision"] and
                       (i==0 or not actions[i-1]["collision"] or
                        e["elapsed_s"]-actions[i-1]["elapsed_s"] >
                        e["dt_s"]+.001) for i,e in enumerate(actions))
            presses=[e for e in self.input_events if e["event"]=="key_down"]
            directions=[e["translation_command"] for e in actions
                        if e["translation_command"]]
            turns=[e["turn_command"] for e in actions if e["turn_command"]]
            gaps=sum(self.timing_gaps)
            result.update(actions=None, attempted_translation_steps=None,
                successful_translation_steps=None, collision_attempts=None,
                collision_fraction=None, heading_turns=None,
                median_inter_action_s=None, simulation_ticks=len(actions),
                key_presses=len(presses), active_command_s=active,
                no_command_s=max(0.,self.elapsed_s()-active-gaps),
                timing_gap_s=gaps, translation_command_s=trans,
                blocked_translation_s=blocked, collision_episodes=starts,
                blocked_translation_fraction=blocked/trans if trans else None,
                translation_reversals=sum(a!=b for a,b in
                                          zip(directions,directions[1:])),
                turn_reversals=sum(a!=b for a,b in zip(turns,turns[1:])),
                time_to_first_action_s=presses[0]["elapsed_s"] if presses
                else None)
        return result


class SmoothController:
    """Advance to monotonic time using <= max_step_s integration steps.

    A late scheduler interval is discarded, never converted to a jump.
    Key transitions integrate the preceding held interval first.
    """
    def __init__(self, trial, now):
        self.trial=trial
        self.trial.smooth=True
        self.last_ns=now
        self.held=set()

    def advance_to(self, now):
        if now<=self.last_ns or self.trial.outcome!="running":
            return []
        start=self.last_ns
        self.last_ns=now
        dt=(now-start)/1e9
        if not self.held:
            return []
        if dt>self.trial.nav["max_gap_s"]:
            self.trial.timing_gaps.append(dt)
            self.held.clear()
            return [dict(event="movement_timing_gap",monotonic_ns=now,
                         dropped_s=dt)]
        records=[]
        stride=round(self.trial.nav["max_step_s"]*1e9)
        while start<now and self.trial.outcome=="running":
            end=min(now,start+stride)
            records.append(self.trial.advance(
                self.held,(end-start)/1e9,end))
            start=end
        return records
