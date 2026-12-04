"""Bounded paired GPU summary; does not authorize or certify a game route."""
import math
def require(v):
    if not v:raise ValueError("invalid paired GPU receipt")
def summarize(c,grid):
    require(type(grid) is list and len(grid)==2 and all(type(n) is int and 1<=n<=64 for n in grid))
    n=grid[0]*grid[1]
    require(type(c) is list and len(c)==45 and all(type(x) is int and 0<=x<=2**32-1 for x in c))
    require(c[0]==n and max(c[1:4])<=n and max(0,c[1]+c[2]-n)<=c[3]<=min(c[1],c[2]))
    require(sum(c[9:25])==c[1] and sum(c[25:41])==c[2])
    require(c[6]<=65535 and c[7]<=65535 and c[8]<=524288)
    if c[1]:
        low=65535-c[7];high=c[6]
        require(low<=high and c[1]*low<=c[4]<=c[1]*high)
    else:require(not any(c[i] for i in (4,6,7)))
    if c[2]:
        require(c[8]<=c[5]<=c[2]*c[8] and all(x<=c[2]*c[8] for x in c[41:45]))
    else:require(not any(c[i] for i in (5,8,41,42,43,44)))
    return {"sample_count":n,"paired_valid_fraction":c[3]/n,"depth_valid_fraction":c[1]/n,
            "depth_mean":c[4]/(65535*c[1]) if c[1] else None,
            "depth_min":(65535-c[7])/65535 if c[1] else None,
            "depth_max":c[6]/65535 if c[1] else None,
            "motion_valid_fraction":c[2]/n,"motion_mean_px":c[5]/(32*c[2]) if c[2] else None,
            "motion_max_px":c[8]/32 if c[2] else None,
            "motion_mean_xy_px":[(c[41]-c[42])/(32*c[2]),(c[43]-c[44])/(32*c[2])] if c[2] else None,
            "depth_histogram":c[9:25],"motion_log2_histogram":c[25:41],
            "raw_buffer_captured":False}
