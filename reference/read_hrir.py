"""Extract numeric SOFA datasets via the system HDF5 high-level C API."""
import ctypes as C
import ctypes.util
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly

def load(path):
    base=C.CDLL(ctypes.util.find_library("hdf5_serial"), mode=C.RTLD_GLOBAL)
    hl=C.CDLL(ctypes.util.find_library("hdf5_serial_hl"))
    hid=C.c_longlong
    base.H5Fopen.argtypes=[C.c_char_p,C.c_uint,hid]
    base.H5Fopen.restype=hid
    base.H5Fclose.argtypes=[hid]
    hl.H5LTget_dataset_ndims.argtypes=[hid,C.c_char_p,C.POINTER(C.c_int)]
    hl.H5LTget_dataset_info.argtypes=[hid,C.c_char_p,C.POINTER(C.c_ulonglong),C.POINTER(C.c_int),C.POINTER(C.c_size_t)]
    hl.H5LTread_dataset_double.argtypes=[hid,C.c_char_p,C.POINTER(C.c_double)]
    f=base.H5Fopen(str(path).encode(),0,0)
    assert f>=0
    def read(name):
        key=name.encode(); nd=C.c_int()
        assert hl.H5LTget_dataset_ndims(f,key,C.byref(nd))>=0
        dims=(C.c_ulonglong*nd.value)()
        cls=C.c_int();sz=C.c_size_t()
        assert hl.H5LTget_dataset_info(f,key,dims,C.byref(cls),C.byref(sz))>=0
        x=np.empty(tuple(dims),dtype=np.float64)
        assert hl.H5LTread_dataset_double(f,key,x.ctypes.data_as(C.POINTER(C.c_double)))>=0
        return x
    try:
        pos=read('SourcePosition'); ir=read('Data.IR'); delay=read('Data.Delay')
        fs=int(read('Data.SamplingRate').flat[0]); receiver=read('ReceiverPosition')
        assert receiver.reshape(2,3)[0,1]>receiver.reshape(2,3)[1,1]
        # This specific asset has no separate delays; measured ITDs in HRIR.
        assert np.max(np.abs(delay))==0,delay
        ix=np.flatnonzero(np.isclose(pos[:,1],0))
        ix=ix[np.argsort(pos[ix,0]%360)]
        assert len(ix)==72 and fs==44100
        filt=resample_poly(ir[ix],160,147,axis=-1)
        filt /= np.max(np.sum(np.abs(filt),axis=-1))
        return pos[ix,0]%360,filt
    finally:
        base.H5Fclose(f)
if __name__=='__main__':
    import sys
    az,h=load(Path(sys.argv[1]));print(az.shape,h.shape)
    np.savez(sys.argv[2],azimuth=az,hrir=h)
