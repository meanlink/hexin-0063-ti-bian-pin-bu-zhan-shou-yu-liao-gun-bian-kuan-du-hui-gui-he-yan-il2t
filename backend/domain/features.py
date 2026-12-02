def vector(raw_mm,feed_mm,bias_cut):
    return [1,raw_mm-24,feed_mm-5,float(bias_cut)]
