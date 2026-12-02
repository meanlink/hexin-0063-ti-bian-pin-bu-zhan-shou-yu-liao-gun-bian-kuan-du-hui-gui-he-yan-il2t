from random import Random

STATIONS=(("MACHINE-A3","东窗走线台",-0.65),("MACHINE-B7","拐角走线台",1.42))


def examples():
    rng=Random(202663)
    for station,title,offset in STATIONS:
        for index in range(60):
            raw=round(rng.uniform(17,39),3)
            feed=round(rng.uniform(2.2,8),3)
            bias=bool(index%2)
            output=0.79*raw-0.24*feed+0.68*float(bias)+offset+rng.uniform(-0.45,0.45)
            yield f"RUN-{station}-{index:02}",station,raw,feed,bias,round(output,4)
