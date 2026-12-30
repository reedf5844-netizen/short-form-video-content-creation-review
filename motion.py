"""Heuristic motion and dissolve candidates for reviewer inspection."""
from collections import deque
import math


def analyze(path, duration):
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise ValueError('Motion analysis requires opencv-python and numpy') from exc
    cap=cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError('Cannot decode video for motion analysis')
    fps=cap.get(cv2.CAP_PROP_FPS)
    if not math.isfinite(fps) or fps<=0:
        cap.release()
        raise ValueError('Video frame rate unavailable')
    frames=deque(maxlen=6)
    shifts=deque(maxlen=max(4,round(fps*0.6)))
    flags=[]
    last_gray=None
    last_time=-1
    frame_no=0
    last_flag={}
    def candidate(kind,start,end):
        if start<0 or end>duration+0.05:return
        end=min(end,duration)
        if start-last_flag.get(kind,-10)<0.6:return
        flags.append(dict(kind=kind,start=start,end=end))
        last_flag[kind]=end
    try:
        while True:
            ok,frame=cap.read()
            if not ok:break
            t=cap.get(cv2.CAP_PROP_POS_MSEC)/1000
            if not math.isfinite(t) or t<=last_time:t=frame_no/fps
            frame_no+=1
            if t<=last_time or t>=duration:continue
            last_time=t
            gray=cv2.cvtColor(cv2.resize(frame,(320,180)),cv2.COLOR_BGR2GRAY)
            if last_gray is not None:
                pts=cv2.goodFeaturesToTrack(last_gray,maxCorners=100,qualityLevel=0.02,minDistance=8)
                shift=None
                if pts is not None and len(pts)>=8:
                    nxt,status,_=cv2.calcOpticalFlowPyrLK(last_gray,gray,pts,None)
                    if nxt is not None:
                        mask=status.ravel()==1
                        if int(mask.sum())>=8:
                            mat,inliers=cv2.estimateAffinePartial2D(pts[mask],nxt[mask],method=cv2.RANSAC,
                                                                  ransacReprojThreshold=2)
                            if mat is not None and inliers is not None and inliers.sum()>=6:
                                shift=mat[:,2]
                if shift is None:
                    shifts.clear()
                else:
                    shifts.append((t,shift))
                    if len(shifts)==shifts.maxlen:
                        v=np.array([q[1] for q in shifts])
                        accel=np.linalg.norm(np.diff(v,axis=0),axis=1)
                        reversals=np.sum(np.sum(v[1:]*v[:-1],axis=1)<-1)
                        if float(np.mean(accel))>1.5 and reversals>=2:
                            candidate('shake_candidate',shifts[0][0],t)
            # Compare six evenly spaced frames over approximately half a second.
            stride=max(1,round(fps*0.1))
            if (frame_no-1)%stride==0:
                frames.append((t,gray.astype(np.float32)))
                if len(frames)==6:
                    first,last=frames[0][1],frames[-1][1]
                    delta=last-first
                    energy=float(np.mean(delta**2))
                    if energy>150:
                        errors=[]
                        for j,(_,im) in enumerate(frames):
                            predicted=first+(j/5)*delta
                            errors.append(float(np.mean((im-predicted)**2)))
                        # Linear blending can resemble a dissolve. Motion can also trigger it.
                        if float(np.mean(errors))/energy<0.12:
                            candidate('dissolve_candidate',frames[0][0],t)
            last_gray=gray
    finally:
        cap.release()
    if frame_no==0:raise ValueError('No frames decoded for motion analysis')
    return flags
