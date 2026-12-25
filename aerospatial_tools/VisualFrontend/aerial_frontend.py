"""Bounded passive camera geometry; monocular translation has unknown scale."""
from dataclasses import dataclass, replace
import math
from time import perf_counter_ns

import cv2
import numpy as np

from aerospatial_tools.visual_geometry import _camera_matrix
from aerospatial_tools.Observation.consumer_fusion import MAX_AGE_NS, SECOND, _clock


MAX_PIXELS = 4096 * 2160
MAX_FEATURES = 1200
COLUMNS, ROWS = 6, 4
MIN_INLIERS = 25
MIN_CELLS = 6
REPROJECTION_PX = 1.
MIN_PARALLAX_PX = 2 * REPROJECTION_PX
PLANAR_SUPPORT = .90


@dataclass(frozen=True)
class GroundConstraint:
    height: object
    world_from_camera_rotation: object
    attitude_error_rad: float
    observation_ns: int


@dataclass(frozen=True)
class ReadoutConstraint:
    calibration: object
    orientation_samples: tuple
    frame_center_ns: int
    epoch: int
    translation_bound_m_s: float
    min_depth_m: float
    max_residual_px: float


@dataclass(frozen=True)
class AerialPair:
    status: str
    reason: str
    rotation: np.ndarray | None = None
    translation_direction: tuple | None = None
    translation_m: tuple | None = None
    scale_provenance: str = "unobservable"
    candidate_tracks: int = 0
    inliers: int = 0
    inlier_fraction: float = 0.
    occupied_cells: int = 0
    tracking_fraction: float = 0.
    median_parallax_px: float | None = None
    median_reprojection_px: float | None = None
    tracker: str = "none"
    shutter_state: str = "uncharacterized"
    shutter_residual_px: float | None = None
    metric_error_bound_m: tuple | None = None
    metric_reason: str = "no-certified-ground-observation"


def _gray(image):
    return (image if image.ndim == 2 else
            cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY if image.shape[2] == 4 else cv2.COLOR_BGR2GRAY))


def _cells(points, shape):
    height, width = shape
    xx = np.floor(points[:, 0]*COLUMNS/width).astype(int).clip(0,COLUMNS-1)
    yy = np.floor(points[:, 1]*ROWS/height).astype(int).clip(0,ROWS-1)
    return yy, xx


def _spatial_count(points, shape):
    yy, xx = _cells(points, shape)
    return len(np.unique(yy*COLUMNS+xx)) if len(np.unique(xx)) >= 2 and len(np.unique(yy)) >= 2 else 0


def _support(a,b,mask,shape):
    from aerospatial_tools.Mapping.native_mapping import visual_spatial_support_native
    native_sup = visual_spatial_support_native(
        a, b, mask, shape, columns=COLUMNS, rows=ROWS,
        minimum_inliers=MIN_INLIERS, minimum_cells=MIN_CELLS,
    )
    if native_sup is not None:
        return native_sup
    count = int(mask.sum())
    cells = min(_spatial_count(a[mask],shape),_spatial_count(b[mask],shape))
    return count, cells, count >= MIN_INLIERS and count > len(mask)/2 and cells >= MIN_CELLS


def _seeds(first):
    h,w = first.shape
    found = []
    for yi in range(ROWS):
        for xi in range(COLUMNS):
            x,y = xi*w//COLUMNS, yi*h//ROWS
            region = first[y:(yi+1)*h//ROWS, x:(xi+1)*w//COLUMNS]
            if min(region.shape)<3:
                continue
            p = cv2.goodFeaturesToTrack(region,MAX_FEATURES//(ROWS*COLUMNS),.02,6)
            if p is not None:
                found.append(p+np.array([x,y],dtype=np.float32))
    return np.concatenate(found) if found else np.empty((0,1,2),dtype=np.float32)


def _inside(points, shape):
    h,w = shape
    return (np.isfinite(points).all(axis=1) & (points[:,0]>=0) & (points[:,0]<w) &
            (points[:,1]>=0) & (points[:,1]<h))


def _flow(a,b):
    p = _seeds(a)
    if len(p)==0:
        return p.reshape(-1,2),p.reshape(-1,2),0
    q,ok,_ = cv2.calcOpticalFlowPyrLK(a,b,p,None)
    if q is None or ok is None:
        return p[:0,0],p[:0,0],len(p)
    forward = (ok.ravel()>0)&_inside(q[:,0],a.shape)
    matched = p[forward]
    q = q[forward]
    if not len(q):
        return p[:0,0],p[:0,0],len(p)
    back,valid,_ = cv2.calcOpticalFlowPyrLK(b,a,q,None)
    if back is None or valid is None:
        return p[:0,0],p[:0,0],len(p)
    keep = (valid.ravel()>0)&(np.linalg.norm((matched-back)[:,0],axis=1)<.7)
    return matched[keep,0].astype(float),q[keep,0].astype(float),len(p)


def _descriptors(a,b):
    detector = cv2.ORB_create(nfeatures=MAX_FEATURES)
    kp0,d0 = detector.detectAndCompute(a,None)
    kp1,d1 = detector.detectAndCompute(b,None)
    empty = np.empty((0,2))
    if d0 is None or d1 is None or min(len(d0),len(d1))<2:
        return empty,empty,len(kp0)
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    def pairs(x,y):
        return {pair[0].queryIdx:(pair[0].trainIdx,pair[0].distance) for pair in matcher.knnMatch(x,y,k=2)
                if len(pair)==2 and pair[0].distance < .72*pair[1].distance}
    forward, back = pairs(d0,d1),pairs(d1,d0)
    accepted = sorted((cost,i,j) for i,(j,cost) in forward.items() if back.get(j,(-1,0))[0]==i)
    if not accepted:
        return empty,empty,len(kp0)
    a0=np.array([kp0[i].pt for _,i,_ in accepted]); b0=np.array([kp1[j].pt for _,_,j in accepted])
    yy,xx=_cells(a0,a.shape); counts=np.zeros((ROWS,COLUMNS),dtype=int)
    keep=[]
    for i,(y,x) in enumerate(zip(yy,xx)):
        if counts[y,x]<MAX_FEATURES//(ROWS*COLUMNS):
            keep.append(i)
            counts[y,x]+=1
    return a0[keep],b0[keep],len(kp0)


def _rays(uv,k):
    v=np.linalg.solve(k,np.c_[uv,np.ones(len(uv))].T).T
    return v/np.linalg.norm(v,axis=1,keepdims=True)


def _read_only(a):
    y=np.asarray(a,dtype=float).copy()
    y.setflags(write=False)
    return y


def _rotation_fit(first, second, x, y, k, shape):
    # Wahba alignment on calibrated unit rays. Projection verifies the fit
    # independently in pixel coordinates before releasing a rotation.
    u,_,vt=np.linalg.svd(y.T@x)
    flip=np.eye(3); flip[2,2]=np.linalg.det(u@vt)
    r=u@flip@vt
    v=(r@x.T).T
    q=v@k.T
    with np.errstate(divide="ignore",invalid="ignore"):
        pixel_error=np.linalg.norm(q[:,:2]/q[:,2,None]-second,axis=1)
    mask=(v[:,2]>0)&(pixel_error<=REPROJECTION_PX)
    count,cells,good=_support(first,second,mask,shape)
    return r,count,cells,good,float(np.median(pixel_error[mask])) if count else None


def _same_patches(a,b,u,v):
    """Check proposed LK feature identities without reusing flow confidence."""
    orb=cv2.ORB_create(nfeatures=MAX_FEATURES,nlevels=1)
    def descriptors(img,uv):
        features=[cv2.KeyPoint(float(x),float(y),31,class_id=i) for i,(x,y) in enumerate(uv)]
        return orb.compute(img,features)
    left,d0=descriptors(a,u)
    right,d1=descriptors(b,v)
    result=np.zeros(len(u),dtype=bool)
    if d0 is None or d1 is None or min(len(d0),len(d1))<2:
        return result
    matches=cv2.BFMatcher(cv2.NORM_HAMMING)
    def unique(x,y):
        return {p[0].queryIdx:p[0].trainIdx for p in matches.knnMatch(x,y,k=2)
                if len(p)==2 and p[0].distance<.72*p[1].distance}
    direct,reverse=unique(d0,d1),unique(d1,d0)
    for i,j in direct.items():
        if reverse.get(j)==i and left[i].class_id==right[j].class_id:
            result[left[i].class_id]=True
    return result


def _relative(first,second,k,shape,geometry_match,shutter_matches,verify_patches):
    x,y=_rays(first,k),_rays(second,k)
    rotation,best_count,best_cells,rotation_ok,err=_rotation_fit(first,second,x,y,k,shape)
    base = dict(candidate_tracks=len(first), inliers=best_count, occupied_cells=best_cells,
                inlier_fraction=best_count/len(first), median_reprojection_px=err)
    if geometry_match is not None:
        g0,g1=geometry_match
        from aerospatial_tools.Observation.ground_scale import estimate_ground_scale
        # A ground observation alone does not attest instantaneous or global
        # shutter geometry. Require the separate timing declaration.
        if not shutter_matches:
            base["metric_reason"]="uncharacterized-shutter"
        else:
            confirmed=verify_patches()
            trusted_first,trusted_second=first[confirmed],second[confirmed]
            meter=estimate_ground_scale(trusted_first,trusted_second,k,g0.world_from_camera_rotation,
                g1.world_from_camera_rotation,g0.height,g1.height,
                first_time_s=g0.observation_ns/SECOND,second_time_s=g1.observation_ns/SECOND,
                attitude_error_rad=max(g0.attitude_error_rad,g1.attitude_error_rad))
            base["metric_reason"]=meter.reason
            if meter.status=="metric":
                rot=np.asarray(g1.world_from_camera_rotation).T@np.asarray(g0.world_from_camera_rotation)
                return AerialPair("metric","surveyed-plane-and-bounded-shutter",rotation=_read_only(rot),
                    translation_m=meter.translation_m, scale_provenance="surveyed-ground-height",
                    metric_error_bound_m=meter.translation_error_bound_m,candidate_tracks=len(trusted_first),
                    inliers=len(meter.inlier_indices),inlier_fraction=meter.support_fraction,
                    occupied_cells=min(_spatial_count(trusted_first[list(meter.inlier_indices)],shape),
                                       _spatial_count(trusted_second[list(meter.inlier_indices)],shape)),
                    median_parallax_px=meter.parallax_px,median_reprojection_px=meter.residual_px,
                    metric_reason=meter.reason)
    if rotation_ok:
        return AerialPair("rotation-only","translation-below-pixel-observability",
                          rotation=_read_only(rotation),**base)
    cv2.setRNGSeed(42)  # Same deterministic RANSAC seed as the legacy solver.
    homography,h=cv2.findHomography(first,second,cv2.RANSAC,REPROJECTION_PX)
    planar=int(h.sum()) if h is not None else 0
    h_ok=h is not None and _support(first,second,h.ravel().astype(bool),shape)[2]
    candidates=[]
    # Preserve the prior positive-depth range when it is stricter than
    # the observable disparity envelope.
    depth_bound=min(50.,max(float(k[0,0]),float(k[1,1]))/MIN_PARALLAX_PX)
    # A minimal fit can converge to an epipolar consensus that has no
    # stable positive-depth pose. Try independent estimators only if the
    # preferred one does not produce a usable geometric hypothesis.
    methods=tuple(dict.fromkeys(getattr(cv2,name) for name in
                  ("RANSAC","USAC_ACCURATE","USAC_MAGSAC") if hasattr(cv2,name)))
    for method in methods:
        try:
            e,med=cv2.findEssentialMat(first,second,k,method=method,prob=.999,threshold=REPROJECTION_PX)
        except cv2.error:
            continue
        if e is None or med is None or not np.isfinite(e).all() or e.shape[1]!=3 or e.shape[0]%3:
            continue
        for essential in np.vsplit(e,e.shape[0]//3):
            try:
                if depth_bound == 50.:
                    _,r,t,matched=cv2.recoverPose(essential,first,second,k,mask=med.copy())
                else:
                    _,r,t,matched,_=cv2.recoverPose(essential,first,second,k,
                        distanceThresh=depth_bound,mask=med.copy())
            except cv2.error:
                continue
            mask=matched.ravel().astype(bool)
            count,cells,good=_support(first,second,mask,shape)
            if not good:
                continue
            angle=np.arccos(np.clip(np.sum(((r@x[mask].T).T)*y[mask],axis=1),-1,1))
            parallax=float(np.median(angle)*min(k[0,0],k[1,1]))
            matrix=np.linalg.inv(k).T@essential@np.linalg.inv(k)
            x0,x1=np.c_[first[mask],np.ones(count)],np.c_[second[mask],np.ones(count)]
            left,right=x1@matrix,x0@matrix.T
            denom=np.sqrt(np.sum(left[:,:2]**2+right[:,:2]**2,axis=1))
            if np.any(denom<=0):
                continue
            error=float(np.median(np.abs(np.sum(x0*left,axis=1))/denom))
            if np.isfinite(parallax) and np.isfinite(error) and error<=REPROJECTION_PX:
                candidates.append((count,cells,error,parallax,r,t.ravel(),mask))
        if candidates and max(c[3] for c in candidates)>=MIN_PARALLAX_PX:
            break
    if not candidates:
        return AerialPair("planar" if h_ok else "lost","unconstrained-homography" if h_ok else "no-distributed-majority",**base)
    count,cells,err,px,r,t,mask=min(candidates,key=lambda v:(v[3]<MIN_PARALLAX_PX,-v[0],-v[1],v[2]))
    quality=dict(candidate_tracks=len(first),inliers=count,inlier_fraction=count/len(first),
                 occupied_cells=cells,median_parallax_px=px,median_reprojection_px=err,
                 metric_reason=base.get("metric_reason","no-certified-ground-observation"))
    if h_ok:
        held=h.ravel().astype(bool)
        refined,_=cv2.findHomography(first[held],second[held],0)
        projection=cv2.perspectiveTransform(first[mask,None,:],refined if refined is not None else homography)[:,0]
        explain=np.linalg.norm(projection-second[mask],axis=1)<MIN_PARALLAX_PX
        independent=np.count_nonzero((~explain)&verify_patches()[mask])
        if planar>=PLANAR_SUPPORT*count or independent<(1-PLANAR_SUPPORT)*count:
            return AerialPair("planar","unconstrained-homography",**quality)
    if px<MIN_PARALLAX_PX:
        return AerialPair("low-parallax","translation-below-pixel-observability",**quality)
    if not np.isfinite(t).all() or np.linalg.norm(t)==0:
        return AerialPair("lost","invalid-translation-direction",**quality)
    return AerialPair("relative","calibrated-unit-direction",rotation=_read_only(r),
                     translation_direction=tuple(map(float,t/np.linalg.norm(t))),**quality)


def _admissible_image(a):
    return (isinstance(a,np.ndarray) and a.ndim in (2,3) and
            (a.ndim==2 or a.shape[2] in (3,4)) and
            a.dtype==np.uint8 and min(a.shape[:2])>=16)


def _dewarp(first,second,k,now,left,right):
    from aerospatial_tools.Observation.rolling_shutter import correct_rolling_shutter
    if not isinstance(left,ReadoutConstraint) or not isinstance(right,ReadoutConstraint):
        return first,second,"incomplete-readout",None
    fixes=[]
    for x,m in ((first,left),(second,right)):
        fixes.append(correct_rolling_shutter(x,intrinsics=k,frame_center_ns=m.frame_center_ns,
             now_ns=now, epoch=m.epoch, calibration=m.calibration,orientation_samples=m.orientation_samples,
             translation_bound_m_s=m.translation_bound_m_s,min_depth_m=m.min_depth_m,max_residual_px=m.max_residual_px))
    problem=next((f for f in fixes if f.status!="corrected"),None)
    if problem is not None:
        return first,second,problem.status,problem.residual_bound_px
    return fixes[0].points_px,fixes[1].points_px,"corrected",max(f.residual_bound_px for f in fixes)


def estimate_aerial_pair(previous,current,intrinsics,prior_receipt_ns,receipt_ns,*,
                         first_epoch=0,second_epoch=0,deadline_ns=None,
                         first_readout=None,second_readout=None,documented_global_shutter=False,
                         first_ground=None,second_ground=None):
    """Return calibrated relative geometry or a visible reason it is inadmissible.

    Callback clocks determine packet ordering only. Ground scale requires
    separate trusted height, orientation, and shutter observations.
    """
    if deadline_ns is not None and type(deadline_ns) is not int:
        return AerialPair("invalid","invalid-deadline")
    def expired():
        return deadline_ns is not None and perf_counter_ns()>=deadline_ns
    if expired():
        return AerialPair("timeout","deadline-before-observation")
    if not all(type(x) is int and x>=0 for x in (first_epoch,second_epoch)):
        return AerialPair("invalid","invalid-epoch")
    if first_epoch!=second_epoch:
        return AerialPair("disconnected","observation-epoch-changed")
    if not _clock(prior_receipt_ns) or not _clock(receipt_ns):
        return AerialPair("invalid","invalid-receipt-clock")
    if not 0<receipt_ns-prior_receipt_ns<=MAX_AGE_NS:
        return AerialPair("stale","receipt-clock-gap")
    if not _admissible_image(previous) or not _admissible_image(current):
        return AerialPair("invalid","invalid-decoded-image")
    if any(math.prod(f.shape[:2])>MAX_PIXELS for f in (previous,current)):
        return AerialPair("resource-limit","decoded-pixel-budget")
    if previous.shape!=current.shape:
        return AerialPair("disconnected","image-shape-changed")
    if type(documented_global_shutter) is not bool:
        return AerialPair("invalid","invalid-shutter-declaration")
    if documented_global_shutter and (first_readout is not None or second_readout is not None):
        return AerialPair("invalid","conflicting-shutter-declarations")
    ground=None
    if first_ground is not None or second_ground is not None:
        if not all(isinstance(x,GroundConstraint) for x in (first_ground,second_ground)):
            return AerialPair("invalid","incomplete-ground-plan")
        if not (_clock(first_ground.observation_ns) and _clock(second_ground.observation_ns)
                and 0<second_ground.observation_ns-first_ground.observation_ns<=MAX_AGE_NS
                and 0<=prior_receipt_ns-first_ground.observation_ns<=MAX_AGE_NS
                and 0<=receipt_ns-second_ground.observation_ns<=MAX_AGE_NS):
            return AerialPair("stale","ground-observation-clock")
        ground=first_ground,second_ground
    try:
        k=_camera_matrix(intrinsics)
        a,b=_gray(previous),_gray(current)
    except (TypeError, ValueError, OverflowError, cv2.error):
        return AerialPair("invalid","invalid-calibration-or-image")
    best=AerialPair("lost","insufficient-distributed-texture")
    preference={"lost":0,"low-parallax":1,"planar":2,"rotation-only":3,"relative":4,"metric":5}
    for name,method in (("raw-flow",_flow),("photometric-flow",_flow),("reciprocal-descriptors",_descriptors)):
        if expired():
            return AerialPair("timeout","deadline-before-tracking")
        try:
            u,v,seeds=method(cv2.equalizeHist(a),cv2.equalizeHist(b)) if name=="photometric-flow" else method(a,b)
        except cv2.error:
            continue
        if expired():
            return AerialPair("timeout","deadline-after-tracking")
        if len(u)<MIN_INLIERS:
            continue
        original_u,original_v=u,v
        quality="documented-global" if documented_global_shutter else "uncharacterized"
        bound=None
        if first_readout is not None or second_readout is not None:
            if any(isinstance(x,ReadoutConstraint) and x.epoch!=epoch
                   for x,epoch in ((first_readout,first_epoch),(second_readout,second_epoch))):
                return AerialPair("disconnected","readout-epoch-changed",shutter_state="disconnected")
            u,v,quality,bound=_dewarp(u,v,k,receipt_ns,first_readout,second_readout)
            if quality!="corrected":
                return AerialPair("readout-degraded","readout-"+quality,candidate_tracks=len(u),
                                  shutter_state=quality,shutter_residual_px=bound,tracker=name)
        try:
            candidate=_relative(u,v,k,a.shape,ground,quality in ("documented-global","corrected"),
                                 lambda: _same_patches(a,b,original_u,original_v))
        except (cv2.error, np.linalg.LinAlgError, ValueError, TypeError):
            continue
        if expired():
            return AerialPair("timeout","deadline-after-geometry")
        candidate=replace(candidate,tracker=name,tracking_fraction=len(u)/max(1,seeds),
                          shutter_state=quality,shutter_residual_px=bound)
        if candidate.status in ("metric","relative"):
            return candidate
        if preference[candidate.status]>preference[best.status] or (
                candidate.status==best.status and candidate.inliers>best.inliers):
            best=candidate
    return best
