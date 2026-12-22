"""Digital reference-field calibration, not acoustic SPL calibration."""
import argparse
import copy
import json
from pathlib import Path
import numpy as np
from config import MODES, load_config, save_json
from sound_design import Encoder

def calibrate(cfg,seed=20261217,seconds=3.65):
    result=copy.deepcopy(cfg)
    report={}
    target=10**(cfg["audio"]["reference_rms_dbfs"]/20)
    for mode in MODES:
        enc=Encoder(cfg,mode,seed)
        nblocks=round(seconds*enc.fs/enc.n)
        energy=0.
        peak=0.
        clip=0
        for _ in range(nblocks):
            def ref(a):
                a=np.asarray(a)
                if mode=="E_path_control":
                    idx=enc.index//enc.samples(
                        enc.p["snapshot_s"])
                    if idx%2:
                        return np.linspace(.4,3.5,len(a))
                return np.ones(len(a))
            y,info=enc.render(ref)
            energy+=float(np.sum(y.astype(float)**2))
            peak=max(peak,info["raw_peak"])
            clip+=info["clipped_samples"]
        if clip:
            raise ValueError(f"{mode} clipped in reference; lower gain.")
        rms=float(np.sqrt(energy/(nblocks*enc.n*2)))
        ratio=target/rms
        new=cfg["audio"]["gain"][mode]*ratio
        if peak*ratio>cfg["audio"]["peak_ceiling"]:
            raise ValueError(f"{mode} target RMS exceeds peak ceiling")
        result["audio"]["gain"][mode]=new
        report[mode]=dict(reference_rms=rms,old_gain=
            cfg["audio"]["gain"][mode],new_gain=new,
            expected_peak=peak*ratio,reference_seconds=
            nblocks*enc.n/enc.fs,seed=seed)
    return result,report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",default=None)
    p.add_argument("--out",required=True)
    p.add_argument("--report",required=True)
    p.add_argument("--seed",type=int,default=20261217)
    args=p.parse_args()
    cfg,report=calibrate(load_config(args.config),args.seed)
    save_json(args.out,cfg)
    save_json(args.report,report)
