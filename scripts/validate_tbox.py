#!/usr/bin/env python3
"""
validate_tbox.py — Validasi sintaks & logika ontology_tbox.ttl (Milestone 1)

Pemakaian:
    python validate_tbox.py ../ontology/ontology_tbox.ttl

Jika rdflib terpasang (pip install rdflib), parsing memakai rdflib.
Jika tidak, dipakai parser Turtle mini bawaan (cukup untuk subset Turtle
yang dipakai file T-Box ini: @prefix, a, ; , [] , ( ) , literal @lang/^^type).

Pemeriksaan logika:
  V01  Sintaks Turtle valid & jumlah triple
  V02  Setiap kelas yang dirujuk (subClassOf/domain/range/disjoint) dideklarasikan owl:Class
  V03  Hierarki kelas memiliki TEPAT SATU akar (single root taxonomy)
  V04  Tidak ada siklus rdfs:subClassOf
  V05  Setiap kelas memiliki rdfs:label, rdfs:comment, dan ex:search_terms
  V06  Setiap object property memiliki rdfs:domain & rdfs:range berupa kelas terdeklarasi
  V07  Setiap datatype property memiliki rdfs:range xsd:* (dan domain kelas, kecuali search_terms)
  V08  Konsistensi rdfs:subPropertyOf: jenis sama, domain(sub) ⊑ domain(super), range(sub) ⊑ range(super)
  V09  Tidak ada siklus rdfs:subPropertyOf
  V10  Tidak ada kelas yang menjadi turunan dua kelas yang saling disjoint
  V11  owl:inverseOf: domain/range saling tertukar
  V12  TransitiveProperty: domain dan range kompatibel
  V13  Sinonim ex:search_terms tidak ambigu (satu istilah → satu kelas; satu istilah → satu properti)
  V14  Individu enumerasi (owl:oneOf) bertipe kelas yang sesuai
"""
import re
import sys
from collections import defaultdict

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
XSD = "http://www.w3.org/2001/XMLSchema#"
EX = "http://example.org/floodrisk#"

# --------------------------------------------------------------------------
# Parser Turtle mini (fallback bila rdflib tidak ada)
# --------------------------------------------------------------------------
TOKEN_RE = re.compile(r'''
    (?P<ws>\s+|\#[^\n]*)
  | (?P<iri><[^>]*>)
  | (?P<str>"(?:[^"\\]|\\.)*")
  | (?P<lang>@[a-zA-Z]+(?:-[a-zA-Z0-9]+)*)
  | (?P<dt>\^\^)
  | (?P<num>[+-]?\d+(?:\.\d+)?)
  | (?P<pname>[A-Za-z][\w\-]*:[\w\-\.]*[\w\-]|[A-Za-z][\w\-]*:|:[\w\-]+)
  | (?P<kw>\ba\b|true|false)
  | (?P<punct>[\.;,\[\]\(\)])
''', re.VERBOSE)


class Literal(str):
    def __new__(cls, v, lang=None, dt=None):
        o = str.__new__(cls, v)
        o.lang, o.dt = lang, dt
        return o


class BNode(str):
    pass


class MiniTurtle:
    def __init__(self, text):
        self.toks = []
        pos = 0
        while pos < len(text):
            m = TOKEN_RE.match(text, pos)
            if not m:
                line = text.count("\n", 0, pos) + 1
                raise SyntaxError(f"Token tidak dikenal di baris {line}: {text[pos:pos+30]!r}")
            pos = m.end()
            if m.lastgroup == "ws":
                continue
            self.toks.append((m.lastgroup, m.group(), text.count("\n", 0, m.start()) + 1))
        self.i = 0
        self.prefixes = {}
        self.triples = []
        self.bn = 0

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None, -1)

    def nxt(self):
        t = self.peek()
        self.i += 1
        return t

    def expect(self, val):
        k, v, ln = self.nxt()
        if v != val:
            raise SyntaxError(f"Baris {ln}: diharapkan '{val}', ditemukan '{v}'")

    def new_bnode(self):
        self.bn += 1
        return BNode(f"_:b{self.bn}")

    def expand(self, pname, ln):
        pfx, local = pname.split(":", 1)
        if pfx not in self.prefixes:
            raise SyntaxError(f"Baris {ln}: prefix '{pfx}:' belum dideklarasikan")
        return self.prefixes[pfx] + local

    def parse(self):
        while self.i < len(self.toks):
            k, v, ln = self.peek()
            if v == "@prefix" or (k == "lang" and v == "@prefix"):
                self.nxt()
                k2, p, ln2 = self.nxt()
                k3, iri, ln3 = self.nxt()
                self.prefixes[p[:-1]] = iri[1:-1]
                self.expect(".")
            else:
                subj = self.subject()
                k, v, ln = self.peek()
                if v != ".":
                    self.pred_obj_list(subj)
                self.expect(".")
        return self.triples

    def subject(self):
        k, v, ln = self.peek()
        if v == "[":
            return self.blank()
        return self.term()

    def term(self):
        k, v, ln = self.nxt()
        if k == "iri":
            return v[1:-1]
        if k == "pname":
            return self.expand(v, ln)
        if k == "kw" and v == "a":
            return RDF + "type"
        if k == "kw" and v in ("true", "false"):
            return Literal(v, dt=XSD + "boolean")
        if k == "num":
            return Literal(v, dt=XSD + ("decimal" if "." in v else "integer"))
        if k == "str":
            lit = bytes(v[1:-1], "utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8")
            k2, v2, _ = self.peek()
            if k2 == "lang":
                self.nxt()
                return Literal(lit, lang=v2[1:])
            if k2 == "dt":
                self.nxt()
                dt = self.term()
                return Literal(lit, dt=dt)
            return Literal(lit)
        if v == "[":
            self.i -= 1
            return self.blank()
        if v == "(":
            self.i -= 1
            return self.collection()
        raise SyntaxError(f"Baris {ln}: term tidak valid '{v}'")

    def blank(self):
        self.expect("[")
        b = self.new_bnode()
        k, v, ln = self.peek()
        if v != "]":
            self.pred_obj_list(b)
        self.expect("]")
        return b

    def collection(self):
        self.expect("(")
        items = []
        while self.peek()[1] != ")":
            items.append(self.term())
        self.expect(")")
        if not items:
            return RDF + "nil"
        head = self.new_bnode()
        cur = head
        for idx, it in enumerate(items):
            self.triples.append((cur, RDF + "first", it))
            nxt = RDF + "nil" if idx == len(items) - 1 else self.new_bnode()
            self.triples.append((cur, RDF + "rest", nxt))
            cur = nxt
        return head

    def pred_obj_list(self, subj):
        while True:
            pred = self.term()
            while True:
                obj = self.term()
                self.triples.append((subj, pred, obj))
                if self.peek()[1] == ",":
                    self.nxt()
                    continue
                break
            if self.peek()[1] == ";":
                self.nxt()
                if self.peek()[1] in (".", "]"):
                    break
                continue
            break


def load_triples(path):
    text = open(path, encoding="utf-8").read()
    try:
        import rdflib  # noqa
        g = rdflib.Graph()
        g.parse(data=text, format="turtle")
        out = []
        for s, p, o in g:
            def conv(x):
                if isinstance(x, rdflib.Literal):
                    return Literal(str(x), lang=x.language, dt=str(x.datatype) if x.datatype else None)
                if isinstance(x, rdflib.BNode):
                    return BNode("_:" + str(x))
                return str(x)
            out.append((conv(s), str(p), conv(o)))
        return out, "rdflib " + rdflib.__version__
    except ImportError:
        return MiniTurtle(text).parse(), "parser Turtle mini (rdflib tidak terpasang)"


# --------------------------------------------------------------------------
# Pemeriksaan logika
# --------------------------------------------------------------------------
def short(u):
    for p, ns in (("ex:", EX), ("owl:", OWL), ("xsd:", XSD), ("rdfs:", RDFS)):
        if isinstance(u, str) and u.startswith(ns):
            return p + u[len(ns):]
    return u


def main(path):
    triples, engine = load_triples(path)
    results = []

    def report(code, ok, msg, detail=None):
        results.append((code, ok, msg, detail or []))

    report("V01", True, f"Sintaks Turtle valid — {len(triples)} triple dibaca ({engine})")

    by_sp = defaultdict(list)
    by_po = defaultdict(set)
    for s, p, o in triples:
        by_sp[(s, p)].append(o)
        by_po[(p, o)].add(s)

    def objs(s, p):
        return by_sp.get((s, p), [])

    def first(s, p):
        v = objs(s, p)
        return v[0] if v else None

    def rdf_list(head):
        out = []
        while head and head != RDF + "nil":
            out.append(first(head, RDF + "first"))
            head = first(head, RDF + "rest")
        return out

    classes = {s for s in by_po[(RDF + "type", OWL + "Class")] if not isinstance(s, BNode)}
    oprops = by_po[(RDF + "type", OWL + "ObjectProperty")]
    dprops = by_po[(RDF + "type", OWL + "DatatypeProperty")]

    # superclass map (named only)
    supers = defaultdict(set)
    for s, p, o in triples:
        if p == RDFS + "subClassOf" and not isinstance(o, BNode) and s in classes:
            supers[s].add(o)

    # V02
    referenced = set()
    for s, p, o in triples:
        if p in (RDFS + "subClassOf", RDFS + "domain", RDFS + "range") and isinstance(o, str) \
                and not isinstance(o, (BNode, Literal)) and o.startswith(EX):
            referenced.add(o)
    for ad in by_po[(RDF + "type", OWL + "AllDisjointClasses")]:
        referenced.update(rdf_list(first(ad, OWL + "members")))
    undeclared = sorted(r for r in referenced if r not in classes)
    report("V02", not undeclared, f"{len(classes)} kelas terdeklarasi; kelas dirujuk tanpa deklarasi: {len(undeclared)}",
           [short(u) for u in undeclared])

    # V03 single root
    roots = sorted(c for c in classes if not any(sc.startswith(EX) for sc in supers[c]))
    report("V03", len(roots) == 1, f"Akar hierarki: {', '.join(short(r) for r in roots)}")

    # ancestors
    def ancestors(c, seen=None):
        seen = set() if seen is None else seen
        for sc in supers.get(c, ()):
            if sc not in seen:
                seen.add(sc)
                ancestors(sc, seen)
        return seen

    # V04 cycle
    cyc = sorted(c for c in classes if c in ancestors(c))
    report("V04", not cyc, f"Siklus subClassOf: {len(cyc)}", [short(c) for c in cyc])

    def subsumed(a, b):
        return a == b or b in ancestors(a) or b == OWL + "Thing"

    # V05 annotations
    missing = []
    for c in sorted(classes):
        lack = [n for n, p in (("label", RDFS + "label"), ("comment", RDFS + "comment"),
                               ("search_terms", EX + "search_terms")) if not objs(c, p)]
        if lack:
            missing.append(f"{short(c)} tanpa {', '.join(lack)}")
    report("V05", not missing, "Kelengkapan label/comment/search_terms setiap kelas", missing)

    # V06 object property domain/range
    bad = []
    for p in sorted(oprops):
        d, r = objs(p, RDFS + "domain"), objs(p, RDFS + "range")
        if len(d) != 1 or len(r) != 1:
            bad.append(f"{short(p)}: domain={len(d)} range={len(r)}")
        elif d[0] not in classes or r[0] not in classes:
            bad.append(f"{short(p)}: domain/range bukan kelas terdeklarasi")
    report("V06", not bad, f"{len(oprops)} object property: domain & range valid", bad)

    # V07 datatype
    bad = []
    for p in sorted(dprops):
        r = objs(p, RDFS + "range")
        d = objs(p, RDFS + "domain")
        if len(r) != 1 or not r[0].startswith(XSD):
            bad.append(f"{short(p)}: range bukan xsd")
        if p != EX + "search_terms" and (len(d) != 1 or d[0] not in classes):
            bad.append(f"{short(p)}: domain tidak valid")
    report("V07", not bad, f"{len(dprops)} datatype property: domain & range xsd valid", bad)

    # V08 subPropertyOf
    bad, pairs = [], []
    allprops = oprops | dprops
    for s, p, o in triples:
        if p != RDFS + "subPropertyOf":
            continue
        pairs.append((s, o))
        if (s in oprops) != (o in oprops):
            bad.append(f"{short(s)} ⊑ {short(o)}: jenis properti berbeda")
            continue
        ds, dsup = first(s, RDFS + "domain"), first(o, RDFS + "domain")
        if ds and dsup and not subsumed(ds, dsup):
            bad.append(f"{short(s)} ⊑ {short(o)}: domain {short(ds)} ⋢ {short(dsup)}")
        rs, rsup = first(s, RDFS + "range"), first(o, RDFS + "range")
        if s in oprops and rs and rsup and not subsumed(rs, rsup):
            bad.append(f"{short(s)} ⊑ {short(o)}: range {short(rs)} ⋢ {short(rsup)}")
        if s in dprops and rs != rsup:
            bad.append(f"{short(s)} ⊑ {short(o)}: range datatype berbeda ({short(rs)} vs {short(rsup)})")
    report("V08", not bad, f"{len(pairs)} relasi subPropertyOf konsisten (domain/range menyempit)", bad)

    # V09 property cycles
    psup = defaultdict(set)
    for s, o in pairs:
        psup[s].add(o)

    def panc(x, seen=None):
        seen = set() if seen is None else seen
        for y in psup.get(x, ()):
            if y not in seen:
                seen.add(y)
                panc(y, seen)
        return seen
    cyc = [short(p) for p in allprops if p in panc(p)]
    report("V09", not cyc, f"Siklus subPropertyOf: {len(cyc)}", cyc)

    # V10 disjoint violations
    disj_pairs = set()
    for ad in by_po[(RDF + "type", OWL + "AllDisjointClasses")]:
        mem = rdf_list(first(ad, OWL + "members"))
        for i, a in enumerate(mem):
            for b in mem[i + 1:]:
                disj_pairs.add(frozenset((a, b)))
    for s, p, o in triples:
        if p == OWL + "disjointWith":
            disj_pairs.add(frozenset((s, o)))
    bad = []
    for c in classes:
        anc = ancestors(c) | {c}
        for pair in disj_pairs:
            a, b = tuple(pair)
            if a in anc and b in anc:
                bad.append(f"{short(c)} turunan {short(a)} dan {short(b)} yang disjoint")
    report("V10", not bad, f"{len(disj_pairs)} pasangan disjoint, tidak ada kelas yang melanggar", bad)

    # V11 inverse
    bad = []
    n_inv = 0
    for s, p, o in triples:
        if p == OWL + "inverseOf":
            n_inv += 1
            if first(s, RDFS + "domain") != first(o, RDFS + "range") or first(s, RDFS + "range") != first(o, RDFS + "domain"):
                bad.append(f"{short(s)} ↔ {short(o)}: domain/range tidak tertukar")
    report("V11", not bad, f"{n_inv} pasangan owl:inverseOf konsisten", bad)

    # V12 transitive
    bad = []
    trans = by_po[(RDF + "type", OWL + "TransitiveProperty")]
    for p in trans:
        d, r = first(p, RDFS + "domain"), first(p, RDFS + "range")
        if not (subsumed(r, d) or subsumed(d, r)):
            bad.append(f"{short(p)}: domain {short(d)} vs range {short(r)} tidak kompatibel")
        if p in dprops:
            bad.append(f"{short(p)}: datatype property tidak boleh transitif")
    report("V12", not bad, f"{len(trans)} TransitiveProperty valid", bad)

    # V13 synonyms
    cls_terms, prop_terms = defaultdict(set), defaultdict(set)
    n_terms = 0
    for s, p, o in triples:
        if p == EX + "search_terms":
            n_terms += 1
            key = str(o).strip().lower()
            if s in classes:
                cls_terms[key].add(s)
            elif s in allprops:
                prop_terms[key].add(s)
    bad = [f'"{t}" → {", ".join(short(x) for x in sorted(v))}' for t, v in sorted(cls_terms.items()) if len(v) > 1]
    bad += [f'"{t}" → {", ".join(short(x) for x in sorted(v))}' for t, v in sorted(prop_terms.items()) if len(v) > 1]
    report("V13", not bad, f"{n_terms} sinonim ex:search_terms, tidak ada istilah ambigu antar kelas/antar properti", bad)

    # V14 enumerations
    bad = []
    n_enum = 0
    for s, p, o in triples:
        if p == OWL + "equivalentClass" and isinstance(o, BNode) and first(o, OWL + "oneOf"):
            for ind in rdf_list(first(o, OWL + "oneOf")):
                n_enum += 1
                if s not in objs(ind, RDF + "type"):
                    bad.append(f"{short(ind)} tidak bertipe {short(s)}")
    report("V14", not bad, f"{n_enum} individu enumerasi bertipe kelas yang benar", bad)

    # ---------- cetak ----------
    print("=" * 78)
    print(" VALIDASI T-BOX :", path)
    print("=" * 78)
    allok = True
    for code, ok, msg, detail in results:
        allok &= ok
        print(f"[{'LULUS' if ok else 'GAGAL'}] {code}  {msg}")
        for d in detail[:20]:
            print("          -", d)
    print("-" * 78)
    depth = {c: len([a for a in ancestors(c) if a.startswith(EX)]) for c in classes}
    print(f"Ringkasan: {len(classes)} kelas | kedalaman maks {max(depth.values())} | "
          f"{len(oprops)} object property | {len(dprops)} datatype property | "
          f"{len(pairs)} subPropertyOf")
    print("HASIL AKHIR:", "SEMUA PEMERIKSAAN LULUS ✅" if allok else "ADA KESALAHAN ❌")
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "ontology_tbox.ttl"))
