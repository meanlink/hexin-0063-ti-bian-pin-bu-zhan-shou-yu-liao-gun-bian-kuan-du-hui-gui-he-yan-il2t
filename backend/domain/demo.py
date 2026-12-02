from random import Random

# The offset is a property of the stitching head, not of the table it currently sits on.
HEADS=(
    ("HEAD-A3","东窗原装机头",-0.65),
    ("HEAD-B7","拐角原装机头",1.42),
)
STATIONS=(
    ("MACHINE-A3","东窗走线台","HEAD-A3"),
    ("MACHINE-B7","拐角走线台","HEAD-B7"),
)


def examples():
    rng=Random(202663)
    for station,title,initial_head in STATIONS:
        offset=dict((head,value) for head,_label,value in HEADS)[initial_head]
        for index in range(60):
            raw=round(rng.uniform(17,39),3)
            feed=round(rng.uniform(2.2,8),3)
            bias=bool(index%2)
            output=0.79*raw-0.24*feed+0.68*float(bias)+offset+rng.uniform(-0.45,0.45)
            yield f"RUN-{station}-{index:02}",station,initial_head,raw,feed,bias,round(output,4)
