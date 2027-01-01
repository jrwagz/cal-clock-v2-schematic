"""gen.py DIR seed...: the boards of test_holes_of_one_net_keep_apart"""
import sys,json,random,os

from route_boards import wall,pad,PLAIN
d=sys.argv[1]; json.dump(PLAIN|{"back_cost":30,"rounds":12},open(f"{d}/o.json","w"))
for seed in range(int(sys.argv[2]),int(sys.argv[3])) if len(sys.argv)==4 else (6,132,143):
    r=random.Random(seed)
    items=[wall(x,y,x+r.uniform(0.3,3),y+r.uniform(0.3,3),(r.randrange(2),)) for x,y in ((r.uniform(1,18),r.uniform(1,9)) for _ in range(9))]
    for n in range(9):
        for c in range(3): items.append(pad(f"N{n}",r.uniform(1,19),r.uniform(1,11),c,0.4,0.4,(r.randrange(2),)))
    json.dump({"outline":[[0,0],[20,0],[20,12],[0,12]],"holes":[],"items":items},open(f"{d}/{seed}.json","w"))
