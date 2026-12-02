import numpy as np
from scipy.optimize import minimize_scalar

from domain.features import vector


def fit(rows):
    """REML random-intercept fit grouped by physical head rather than station code.

    A trial keeps its recorded station for the audit trail, but the random effect is
    the head's own bias; after a swap the same head must carry its offset with it.
    """
    groups_by_head=sorted({row["head_code"] for row in rows})
    x=np.asarray([vector(r["raw_mm"],r["feed_mm"],r["bias_cut"]) for r in rows])
    y=np.asarray([r["final_mm"] for r in rows])
    groups=[np.asarray([r["head_code"] == code for r in rows]) for code in groups_by_head]
    if min(np.count_nonzero(g) for g in groups)<12 or np.linalg.matrix_rank(x)<x.shape[1]:
        raise ValueError("mixed_effect_calibration_lacks_independent_width_trials")

    def solve(logratio):
        ratio=np.exp(logratio)
        size=np.asarray([np.count_nonzero(g) for g in groups])
        weight=ratio/(1+ratio*size)
        vx,vy=x.copy(),y.copy()
        for group,w in zip(groups,weight,strict=True):
            vx[group]-=w*x[group].sum(axis=0)
            vy[group]-=w*y[group].sum()
        gram=x.T@vx
        beta=np.linalg.solve(gram,x.T@vy)
        residual=y-x@beta
        random=np.asarray([w*residual[g].sum() for g,w in zip(groups,weight,strict=True)])
        variance=(residual@residual-sum(w*residual[g].sum()**2 for g,w in zip(groups,weight,strict=True)))/(len(y)-x.shape[1])
        if variance<=0:
            return float("inf"),beta,random,variance,ratio
        score=np.log1p(ratio*size).sum()+np.linalg.slogdet(gram)[1]+(len(y)-x.shape[1])*np.log(variance)
        return float(score),beta,random,float(variance),float(ratio)

    search=minimize_scalar(lambda q:solve(q)[0],bounds=(-8,8),method="bounded")
    objective,beta,random,error_variance,ratio=solve(search.x)
    if not search.success or not np.isfinite(objective):
        raise ValueError("mixed_effect_fit_did_not_converge")
    return beta,dict(zip(groups_by_head,random,strict=True)),error_variance,error_variance*ratio
