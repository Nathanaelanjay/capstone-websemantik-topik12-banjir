"""Membangkitkan diagram pohon taksonomi (DOT) langsung dari ontology_tbox.ttl."""
import sys, subprocess
sys.path.insert(0, ".")
from validate_tbox import load_triples, RDF, RDFS, OWL, EX, BNode
tr, _ = load_triples(sys.argv[1])
classes = {s for s, p, o in tr if p == RDF+"type" and o == OWL+"Class" and not isinstance(s, BNode)}
edges = [(s, o) for s, p, o in tr if p == RDFS+"subClassOf" and s in classes and o in classes]
inferred = {s for s, p, o in tr if p == RDFS+"comment" and str(o).startswith("INFERRED")}
top = {s for s, o in edges if o == EX+"EntitasMitigasiBanjir"}
pal = {"EntitasSpasial":"#DCEBFA","Peristiwa":"#FDE7D6","Agen":"#E3F4E1","RencanaMitigasi":"#F1E4F7","KonsepRisiko":"#FFF4CC","SumberInformasi":"#E8E8E8"}
parent = dict(edges)
def branch(c):
    while parent.get(c) and parent[c] != EX+"EntitasMitigasiBanjir": c = parent[c]
    return c.split("#")[1]
L = ['digraph T { rankdir=LR; splines=spline; nodesep=0.12; ranksep=0.45; node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=10, height=0.3]; edge [arrowtail=empty, color="#666666"];']
for c in sorted(classes):
    n = c.split("#")[1]
    if c == EX+"EntitasMitigasiBanjir":
        L.append(f'"{n}" [fillcolor="#1F3A5F", fontcolor=white, fontsize=12, label="{n}\\n(single root)"];')
    else:
        col = pal.get(branch(c), "#FFFFFF")
        extra = ', style="rounded,filled,dashed", color="#C0392B", fontcolor="#C0392B"' if c in inferred else ''
        L.append(f'"{n}" [fillcolor="{col}"{extra}];')
for s, o in edges:
    L.append(f'"{s.split("#")[1]}" -> "{o.split("#")[1]}" [dir=back];'.replace('"'+s.split("#")[1]+'" -> "'+o.split("#")[1]+'"', '"'+o.split("#")[1]+'" -> "'+s.split("#")[1]+'"'))
L.append('legend [shape=note, fillcolor="#FFFFFF", fontsize=9, label="Garis panah = rdfs:subClassOf\\nKotak merah putus-putus = kelas hasil inferensi (Tahap 4)"];')
L.append("}")
open(sys.argv[2], "w").write("\n".join(L))
print(len(classes), "kelas,", len(edges), "edge")
