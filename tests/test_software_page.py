"""Kosika Software in Studio: shots open by running their Kosika file, and an
edited shot is saved as a new Kosika file that builds to the same scene."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kosika import software_page as sp


class SoftwarePageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp())
        self.env = mock.patch.dict(os.environ, {"KOSIKA_SOFTWARE_HOME": str(self.home)})
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        shutil.rmtree(self.home, ignore_errors=True)

    def test_examples_are_listed_and_the_benchmark_is_not(self) -> None:
        names = [s["name"] for s in sp.shots()["shots"]]
        self.assertIn("first_short", names)
        self.assertNotIn("rig", names)

    def test_names_are_made_safe(self) -> None:
        self.assertEqual(sp._clean_name("My Spark!"), "my_spark")
        self.assertEqual(sp._clean_name("../../etc"), "etc")
        with self.assertRaises(sp.SoftwareError):
            sp._clean_name("  ")

    def test_numbers_are_written_as_kosika_numbers(self) -> None:
        self.assertEqual(sp._num(0.95), "0.95")
        self.assertEqual(sp._num(-0.0), "0")
        self.assertEqual(sp._num(30), "30")
        self.assertEqual(sp._num(1 / 3), "0.3333")
        self.assertEqual(sp._text('say "hi"'), '"say \\"hi\\""')

    def test_an_edited_shot_saves_as_kosika_and_builds_to_the_same_scene(self) -> None:
        opened = sp.open_shot("first_short")
        self.assertEqual(opened["problems"], [])
        scene = opened["scene"]
        scene["tracks"].append({"part": "head", "axis": "z", "keys": [{"t": 1, "v": 12}]})
        saved = sp.save_shot("Kiran tilts", scene)
        self.assertTrue((self.home / "kiran_tilts.kos").is_file())
        self.assertEqual(saved["problems"], [])
        again = saved["scene"]
        self.assertEqual(again["title"], scene["title"])
        self.assertEqual(again["look"], scene["look"])
        self.assertEqual(len(again["tracks"]), len(scene["tracks"]))
        tilt = [t for t in again["tracks"] if t["part"] == "head" and t["axis"] == "z"]
        self.assertEqual([(k["t"], k["v"]) for k in tilt[0]["keys"]], [(1, 12)])
        names = [s["name"] for s in sp.shots()["shots"] if not s["example"]]
        self.assertEqual(names, ["kiran_tilts"])

    def test_kosika_finds_the_problems_not_the_page(self) -> None:
        scene = sp.open_shot("first_short")["scene"]
        scene["tracks"].append({"part": "root", "axis": "py", "keys": [{"t": 2, "v": 0.5}]})
        saved = sp.save_shot("sinking", scene)
        self.assertIn("a foot goes through the floor", saved["problems"])

    def test_a_face_and_a_lantern_save_and_kosika_checks_the_face(self) -> None:
        scene = sp.open_shot("first_short")["scene"]
        scene["tracks"].append({"part": "head", "axis": "smile", "keys": [{"t": 1, "v": 0.8}, {"t": 2, "v": -0.4}]})
        scene["props"].append({"kind": "lantern", "at": [0.3, 0, 0.4], "size": 0.1, "t0": 0, "t1": 3})
        saved = sp.save_shot("smiling", scene)
        self.assertEqual(saved["problems"], [])
        smile = [t for t in saved["scene"]["tracks"] if t["part"] == "head" and t["axis"] == "smile"]
        self.assertEqual([(k["t"], k["v"]) for k in smile[0]["keys"]], [(1, 0.8), (2, -0.4)])
        self.assertIn("lantern", [p["kind"] for p in saved["scene"]["props"]])
        scene["tracks"].append({"part": "chest", "axis": "blink", "keys": [{"t": 1, "v": 2}]})
        said = sp.save_shot("odd face", scene)["problems"]
        self.assertIn("chest has a face track blink; only the head has a face", said)
        self.assertIn("the face's blink goes to 2; keep it from -1 to 1", said)

    def test_a_painted_shot_saves_and_the_player_carries_its_renderer(self) -> None:
        scene = sp.open_shot("first_short")["scene"]
        scene["look"] = "painted"
        saved = sp.save_shot("painted", scene)
        self.assertEqual(saved["problems"], [])
        self.assertEqual(saved["scene"]["look"], "painted")
        page = sp.player().decode("utf-8")
        self.assertNotIn('<script src="painted.js">', page)
        self.assertIn("window.KosikaPainted=function(gl)", page)
        self.assertIn('<option value="painted">Painted</option>', page)

    def test_a_shot_saves_in_a_film_style_and_the_player_paints_what_kosika_checked(self) -> None:
        scene = sp.open_shot("first_short")["scene"]
        scene["look"] = "rangoli"
        saved = sp.save_shot("printed", scene)
        self.assertEqual(saved["problems"], [])
        self.assertEqual(saved["scene"]["look"], "rangoli")
        page = sp.player().decode("utf-8")
        for name in ("figure.js", "styles_data.js", "styles.js"):
            self.assertNotIn(f'<script src="{name}">', page)
        self.assertIn("window.KosikaStyles=", page.replace(" = ", "="))
        self.assertIn("window.KosikaFigure=", page.replace(" = ", "="))
        # The baked file must be what the Kosika file says today, not an older copy of it.
        path = Path(sp.PLAYER).parent.parent / "examples" / "software" / "film_styles.kos"
        run = subprocess.run(
            [sys.executable, "-m", "kosika.cli", "run", str(path), "--json"],
            capture_output=True, text=True, encoding="utf-8", cwd=self.home, check=True,
            env={**os.environ, "PYTHONPATH": str(path.parents[2])},
        )
        made = json.loads(run.stdout)
        self.assertEqual(made["problems"], [])
        baked = (Path(sp.PLAYER).parent / "styles_data.js").read_text(encoding="utf-8")
        data = json.loads(baked.split("window.KosikaStyleData=", 1)[1].strip().rstrip(";"))
        self.assertEqual(data, made["styles"])
        for style in data:
            self.assertIn(f'<option value="{style["name"]}">', page)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_country_pieces_are_whole_and_always_the_same(self) -> None:
        # each piece is built from its numbers alone: no broken corner, nothing under the ground, the
        # size asked for, and the same again from the same seed but not from another
        here = Path(sp.PLAYER).parent
        script = r"""
        global.window=globalThis;require(process.argv[1]);require(process.argv[2]);
        const S=KosikaStyleData[0],out={};
        for(const [k,at,seed] of [['house',[1,2,5,4.6,3.6,0,1],6],['rock',[1,2,.8,1],3],['cedar',[1,2,7,2.2,1],4],['drystone',[1,2,5,.9,.5,0,1],6],['meadow',[1,2,8,6,1],4]]){
          const make=a=>Array.from(KosikaCountry.build([{kind:k,at:a,size:.6}],S)),a=make(at);KosikaCountry.build([{kind:'rock',at:[9,9,1,9],size:1}],S);
          const other=at.slice();other[seed]+=1;let low=9,wide=0,kinds=new Set();for(let i=0;i<a.length;i+=10){low=Math.min(low,a[i+1]);wide=Math.max(wide,Math.abs(a[i]-1));kinds.add(Math.floor(a[i+9]))}
          out[k]={whole:a.length>0&&a.length%30===0&&a.every(isFinite),same:JSON.stringify(make(at))===JSON.stringify(a),differs:JSON.stringify(make(other))!==JSON.stringify(a),low,wide,kinds:[...kinds]}}
        console.log(JSON.stringify(out));
        """
        run = subprocess.run(["node", "-e", script, str(here / "country.js"), str(here / "styles_data.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        got = json.loads(run.stdout)
        for kind, widest in (("house", 3.4), ("rock", 1.3), ("cedar", 3.6), ("drystone", 2.8), ("meadow", 4.3)):
            with self.subTest(kind=kind):
                q = got[kind]
                self.assertTrue(q["whole"] and q["same"] and q["differs"], q)
                self.assertGreater(q["low"], -0.12)
                self.assertLess(q["wide"], widest)
                self.assertTrue(set(q["kinds"]) <= {5, 13, 14, 15}, q)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_a_cloak_draws_the_same_from_any_frame_and_stays_off_the_body(self):
        script = """
require(process.argv[1]);const C=globalThis.KosikaCloth,I=[1,0,0,0,1,0,0,0,1];
const J={root:[0,.95,0],chest:[0,1.05,0],head:[0,1.55,0],arm_l:[.235,1.47,0],arm_r:[-.235,1.47,0],fore_l:[.235,1.16,0],fore_r:[-.235,1.16,0],thigh_l:[.095,.93,0],thigh_r:[-.095,.93,0],shin_l:[.095,.48,0],shin_r:[-.095,.48,0]};
const pose=t=>Object.fromEntries(Object.entries(J).map(([n,p])=>[n,{r:I,t:[p[0],p[1],p[2]+.5*Math.min(1,Math.max(0,(t-.4)/.2))]}]));
const made=()=>C.make(C.of('hero, red cloak, long sash'),pose,0,[0,-5],1),a=made(),b=made();
for(let i=0;i<=24;i++)a.at(i/24);
const A=a.at(1),B=b.at(1);let same=0,deep=0,long=0;
A.forEach((s,k)=>{s.p.forEach((v,i)=>{same=Math.max(same,Math.abs(v-B[k].p[i]))});
  for(let i=s.cols;i<s.rows*s.cols;i++){const p=[0,1,2].map(q=>s.p[i*3+q]);for(const [n,x,y,r] of C.BODY){const m=pose(1)[n].t,u=x.map((v,q)=>v+m[q]),e=y.map((v,q)=>v-x[q]),w=Math.max(0,Math.min(1,e.reduce((c,v,q)=>c+v*(p[q]-u[q]),0)/e.reduce((c,v)=>c+v*v,0)));deep=Math.max(deep,r-Math.hypot(...p.map((v,q)=>v-u[q]-e[q]*w)))}}
  for(let j=0;j<s.cols;j++){let whole=0;for(let i=0;i<s.rows-1;i++){const o=(i*s.cols+j)*3,d=o+s.cols*3;whole+=Math.hypot(s.p[d]-s.p[o],s.p[d+1]-s.p[o+1],s.p[d+2]-s.p[o+2])}long=Math.max(long,whole/s.sheet.long)}}); // from the held edge to the hem
console.log(JSON.stringify({n:A.length,none:C.of('hero, red sash').length,same,deep,long}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "cloth.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        out = json.loads(run.stdout)
        self.assertEqual((out["n"], out["none"], out["same"]), (3, 0, 0))
        self.assertLess(out["deep"], 0.02, "the cloth sinks into the body")
        self.assertLess(out["long"], 1.12, "the cloth stretches")

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_a_cloaks_pleats_stand_out_from_the_back_and_its_clasps_lie_on_the_chest(self):
        script = """
require(process.argv[1]);const C=globalThis.KosikaCloth,I=[1,0,0,0,1,0,0,0,1];
// a flat sheet hanging behind a body that stands at z = 0: whatever the pleats do, no point may come closer to it
const s=C.of('red cloak')[0],p=new Float32Array(s.rows*s.cols*3);for(let i=0;i<s.rows;i++)for(let j=0;j<s.cols;j++){const o=(i*s.cols+j)*3;p[o]=(j/(s.cols-1)-.5);p[o+1]=1.4-i/(s.rows-1);p[o+2]=-.3}
let near=-9,far=9,dark=9,light=0,trim=new Set();C.draw({sheet:s,rows:s.rows,cols:s.cols,p,outward:false},[0,1,-5],{out:'out',in:'in',trim:'trim'},(a,b,c,na,nb,nc,col,tone)=>{for(const q of [a,b,c]){near=Math.max(near,q[2]);far=Math.min(far,q[2])}if(col==='trim')tone.forEach(v=>trim.add(v));else{dark=Math.min(dark,...tone);light=Math.max(light,...tone)}});
// a chest that is a ball: the clasps and the cord stay within a finger's breadth of it, on any build
const off=[.10,.14].map(R=>{const front=(x,y)=>Math.sqrt(Math.max(0,.2*.2-x*x-(y-.4)*(y-.4)))+R;let lo=9,hi=-9;C.clasp({r:I,t:[0,0,0]},'gold',(a,b,c)=>{for(const q of [a,b,c]){const d=q[2]-front(q[0],q[1]);lo=Math.min(lo,d);hi=Math.max(hi,d)}},front);return [lo,hi]});
console.log(JSON.stringify({near,far,dark,light,trim:[...trim],off}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "cloth.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        out = json.loads(run.stdout)
        self.assertLess(out["near"], -0.299, "a pleat goes in towards the body")
        self.assertLess(out["far"], -0.32, "the cloak hangs flat")
        self.assertLess(out["dark"], 0.7)
        self.assertGreater(out["light"], 1.1)
        self.assertEqual(out["trim"], [1], "the border takes the pleats' shading")
        for lo, hi in out["off"]:
            self.assertGreater(lo, -0.02, "a clasp sinks into the chest")
            self.assertLess(hi, 0.03, "a clasp stands off the chest")

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_hair_and_cloth_lag_then_settle_and_any_frame_can_be_drawn_alone(self) -> None:
        script = r"""
const fs=require('fs');global.window={};(0,eval)(fs.readFileSync(process.argv[1],'utf8'));
const I=[1,0,0,0,1,0,0,0,1],run=t=>4*Math.min(1,Math.max(0,t-1)); // still, then 4 m/s along x for a second, then still
const pose=t=>({root:{r:I,t:[run(t),.95,0]},head:{r:I,t:[run(t),1.5,0]}}),stood=t=>({root:{r:I,t:[4,.95,0]},head:{r:I,t:[4,1.5,0]}});
const at=(p,t)=>[...window.KosikaFigure.sway(p,'',t,[0,0],0)],far=t=>at(pose,t).map((v,i)=>v-at(stood,t)[i]);
console.log(JSON.stringify({start:far(1.15),stop:far(2.15),settled:far(4.5),again:[at(pose,1.7),(at(pose,3),at(pose,.2),at(pose,1.7))]}));
"""
        figure = Path(sp.PLAYER).parent / "figure.js"
        run = subprocess.run(["node", "-e", script, str(figure)], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        for name, tip in (("hair", 3), ("sash", 9), ("skirt", 15)):
            self.assertLess(made["start"][tip], -0.01, f"{name} should be left behind when the figure sets off")
            self.assertGreater(made["stop"][tip], 0.01, f"{name} should swing past when the figure stops")
        self.assertLess(max(abs(v) for v in made["settled"]), 0.003)
        self.assertEqual(made["again"][0], made["again"][1])

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_every_expression_draws_a_different_face_and_only_an_open_mouth_drops_the_jaw(self) -> None:
        script = r"""
const fs=require('fs');global.window={};(0,eval)(fs.readFileSync(process.argv[1],'utf8'));
const c=[.5,.5,.5],out={};
for(const [name,[smile,brow,open,blink,skew]] of Object.entries(JSON.parse(process.argv[2]))){
  const f=window.KosikaFigure.face({smile,brow,open,blink,skew,gaze:[0,0],lit:1,look:{},white:c,iris:c,pupil:c,ink:c,hair:c,skin:c,dark:c});
  const n=[...f.strips.flatMap(s=>[...s.a,...s.b]),...f.lines.flatMap(l=>l.pts)].flat();
  out[name]={drawn:JSON.stringify([f.strips,f.lines]),jaw:f.jaw,sound:n.every(v=>Number.isFinite(v)&&Math.abs(v)<.25)}}
console.log(JSON.stringify(out));
"""
        player = Path(sp.PLAYER).read_text(encoding="utf-8")
        dials = {name: [float(v) for v in values.split(",")] for name, values in re.findall(r"(\w+):\[([-\d.,]+)\]", player.split("const EXPR=", 1)[1].split("};", 1)[0])}
        self.assertGreaterEqual(len(dials), 9)
        figure = Path(sp.PLAYER).parent / "figure.js"
        run = subprocess.run(["node", "-e", script, str(figure), json.dumps(dials)], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        self.assertEqual(len({face["drawn"] for face in made.values()}), len(dials))
        for name, face in made.items():
            self.assertTrue(face["sound"], name)
            self.assertEqual(face["jaw"] > 0, dials[name][2] > 0, name)

    def test_the_editor_knows_every_feeling_kosika_does_and_with_the_same_dials(self) -> None:
        root = Path(sp.PLAYER).parent.parent
        std = (root / "kosika" / "std" / "software_ik.kos").read_text(encoding="utf-8")
        acting = (root / "kosika" / "std" / "software_acting.kos").read_text(encoding="utf-8")
        named = re.findall(r'"(\w+)"', std.split("fn sw_expressions()", 1)[1].split("}", 1)[0])
        dials = {name: [float(v) for v in values.split(",")] for name, values in re.findall(r'if name == "(\w+)" \{ return \[([-\d., ]+)\] \}', std.split("fn sw_expression(", 1)[1].split("return [0, 0, 0, 0]", 1)[0])}
        one_sided = re.findall(r'"(\w+)"', acting.split("fn ac_skew(", 1)[1].split("{ 0.8 }", 1)[0])
        player = Path(sp.PLAYER).read_text(encoding="utf-8")
        shown = {name: [float(v) for v in values.split(",")] for name, values in re.findall(r"(\w+):\[([-\d.,]+)\]", player.split("const EXPR=", 1)[1].split("};", 1)[0])}
        self.assertEqual(sorted(shown), sorted(named))
        for name in named:
            self.assertEqual(shown[name][:4], dials.get(name, [0, 0, 0, 0]), name)
            self.assertEqual(shown[name][4:], [0.8] if name in one_sided else [], name)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_dials_add_up_to_one_feeling_at_a_time(self) -> None:
        script = r"""
const fs=require('fs');global.window={};(0,eval)(fs.readFileSync(process.argv[1],'utf8'));const F=window.KosikaFigure.feelOf;
console.log(JSON.stringify({calm:F(0,0,0),afraid:F(-.6,.8,.45),weeping:F(-1,.6,.3),shouting:F(-.3,-1,.95),laughing:F(1,.7,1)}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "figure.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        felt = json.loads(run.stdout)
        self.assertEqual(max(felt["calm"].values()), 0)
        self.assertGreater(felt["afraid"]["fear"], 0.7)
        self.assertLess(felt["afraid"]["grief"], 0.3)
        self.assertEqual(felt["weeping"]["fear"], 0)
        self.assertGreater(felt["weeping"]["grief"], 0.9)
        self.assertGreater(felt["shouting"]["anger"], 0.9)
        self.assertGreater(felt["laughing"]["joy"], 0.9)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_a_city_grows_the_same_from_its_seed_and_leaves_its_middle_open(self) -> None:
        script = r"""
const fs=require('fs');for(const f of process.argv.slice(1))(0,eval)(fs.readFileSync(f,'utf8'));
const C=globalThis.KosikaCity,at=[0,-84,0,26,8,90],a=C.build(at,520),b=C.build(at,520),c=C.build([0,-84,0,26,9,90],520);
let near=1e9,sound=a.tris.length%30===0;for(let i=0;i<a.tris.length;i++)sound=sound&&Number.isFinite(a.tris[i]);
for(const q of a.towers)near=Math.min(near,Math.hypot(q.x,q.z)-Math.hypot(q.w,q.d)/2);
// what each corner says it is: a wall, plain stone or a dome; and how near any stonework comes to the open middle
const parts={wall:0,stone:0,dome:0};let stone=1e9;for(let i=0;i<a.tris.length;i+=10){const k=a.tris[i+7]*8,t=Math.round(k);if(t>5)continue;parts[Math.abs(k-t)<.12?'wall':k>t?'stone':'dome']++;stone=Math.min(stone,Math.hypot(a.tris[i],a.tris[i+2]))}
const L=globalThis.KosikaLettering;
console.log(JSON.stringify({parts,stone,triangles:a.tris.length/30,same:Buffer.compare(Buffer.from(a.tris.buffer),Buffer.from(b.tris.buffer))===0,other:JSON.stringify(a.towers)!==JSON.stringify(c.towers),
  towers:a.towers.length,near,sound,longer:L.measure('THE WIND')>L.measure('WIND'),unknown:Number.isFinite(L.measure('~'))}));
"""
        here = Path(sp.PLAYER).parent
        run = subprocess.run(["node", "-e", script, str(here / "city.js"), str(here / "lettering.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        for name in ("same", "other", "sound", "longer", "unknown"):
            self.assertTrue(made[name], name)
        self.assertGreater(made["towers"], 400)
        self.assertGreaterEqual(made["near"], 26)
        self.assertTrue(all(made["parts"].values()), made["parts"])
        self.assertGreater(made["stone"], 24)  # balconies and piers stay out of the middle too
        self.assertLess(made["triangles"], 800_000)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_a_rooftop_is_flat_to_stand_on_inside_its_rail(self) -> None:
        script = r"""
(0,eval)(require('fs').readFileSync(process.argv[1],'utf8'));
const v=globalThis.KosikaCity.terrace([1,2,9,8,80],[.1,.2,.3],[.7,.8,.9]);let sound=v.length%30===0,open=0,low=0,colours=new Set();
for(let i=0;i<v.length;i+=10){for(let k=0;k<10;k++)sound=sound&&Number.isFinite(v[i+k]);const [x,y,z]=[v[i]-1,v[i+1],v[i+2]-2];
  // clear of the rail and of the pavilion in the far right corner, nothing may stick up
  if(Math.abs(x)<4&&Math.abs(z)<3.5&&!(x>1.2&&z<-.8))open=Math.max(open,y);low=Math.min(low,y);colours.add(v[i+6].toFixed(1)+v[i+9])}
console.log(JSON.stringify({sound,open,low,colours:[...colours].sort()}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "city.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        self.assertTrue(made["sound"])
        self.assertLess(made["open"], 0.02)
        self.assertAlmostEqual(made["low"], -80, places=3)
        self.assertEqual(made["colours"], ["0.111", "0.711"])

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_what_stands_on_a_roof_keeps_its_middle_clear_and_only_its_cloth_moves(self) -> None:
        script = r"""
(0,eval)(require('fs').readFileSync(process.argv[1],'utf8'));
const C=globalThis.KosikaCity,k=v=>[v,v,v],c={stone:k(.1),trim:k(.2),clay:k(.3),cloth:k(.4),cloth2:k(.5),wood:k(.6)},at=[1,2,15,14,3],a=C.dressing(at,c,1),b=C.dressing(at,c,1),d=C.dressing(at,c,1.7);
let sound=a.length%30===0,near=1e9,out=0,moved=new Set();for(let i=0;i<a.length;i+=10){for(let j=0;j<10;j++)sound=sound&&Number.isFinite(a[i+j]);const x=a[i]-1,z=a[i+2]-2;near=Math.min(near,Math.hypot(x,z));out=Math.max(out,Math.abs(x)-7.5,Math.abs(z)-7);
  if(Math.abs(a[i]-d[i])+Math.abs(a[i+1]-d[i+1])+Math.abs(a[i+2]-d[i+2])>1e-6)moved.add(a[i+6])}
console.log(JSON.stringify({sound,same:JSON.stringify(a)===JSON.stringify(b),near,out,moved:[...moved].sort(),bowls:C.bowls(at)}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "city.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        self.assertTrue(made["sound"] and made["same"])
        self.assertGreater(made["near"], 3.5)  # room for a fight
        self.assertLess(made["out"], 0.5)
        self.assertEqual(made["moved"], [0.2, 0.4, 0.5, 0.6])  # flags, their cords and the banners
        # std/software.kos says where the bowls are, so that fire can be put in them
        for (x, z), (u, v) in zip(made["bowls"], [[1 - 7.5 + 1.7, 2 - 14 * 0.2], [1 - 7.5 + 1.7, 2 + 14 * 0.24]]):
            self.assertAlmostEqual(x, u)
            self.assertAlmostEqual(z, v)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_only_a_long_garment_has_a_hem_and_the_eyes_light_stays_inside_the_eye(self) -> None:
        script = r"""
globalThis.window=globalThis;const fs=require('fs'),path=require('path');for(const f of ['figure.js','wardrobe.js'])(0,eval)(fs.readFileSync(path.join(process.argv[1],f),'utf8'));
const hems=Object.fromEntries(['kurta','overcoat','dress','hoodie','jacket',null].map(outer=>[outer,KosikaWardrobe.hem({outer})]));
const F=KosikaFigure,c=[.5,.5,.5],white=[1,1,1],iris=[.3,.2,.1],out=[];
for(const look of [{},{woman:true},{bulk:1}])for(const lit of [1,-1])for(const blink of [0,.5]){
  const f=F.face({blink,smile:0,brow:0,open:0,look,white,iris,pupil:[0,0,0],ink:[0,0,0],hair:c,skin:c,dark:c,lit});
  const box=s=>{const p=[...s.a,...s.b],x=p.map(q=>q[0]),y=p.map(q=>q[1]);return [Math.min(...x),Math.max(...x),Math.min(...y),Math.max(...y)]};
  const at=f.strips.findIndex(s=>s.col.every(v=>v===1)),eye=box(f.strips[at]),next=f.strips.findIndex((s,i)=>i>at&&s.col===iris),i=box(f.strips[next]);
  out.push(Math.max(eye[0]-i[0],i[1]-eye[1],eye[2]-i[2],i[3]-eye[3]))}
console.log(JSON.stringify({hems,over:Math.max(...out)}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent)], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        for name in ("kurta", "overcoat", "dress"):
            self.assertLess(made["hems"][name], -0.2, name)
        self.assertEqual([made["hems"][name] for name in ("hoodie", "jacket", "null")], [0, 0, 0])
        self.assertLess(made["over"], 0.0015)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_faces_differ_and_an_eye_at_rest_is_cut_by_its_lids(self) -> None:
        script = r"""
globalThis.window=globalThis;(0,eval)(require('fs').readFileSync(process.argv[1],'utf8'));
const F=window.KosikaFigure,c=[.5,.5,.5],iris=[.3,.2,.1],out={};
for(const [n,look] of Object.entries({man:{},lean:{bulk:-.6},broad:{bulk:1},woman:{woman:true},sharp:{face:{eyes:'sharp'}},wide:{face:{eyes:'wide'}}})){
  const f=F.face({blink:0,smile:0,brow:0,open:0,look,white:[1,1,1],iris,pupil:[0,0,0],ink:[0,0,0],hair:c,skin:c,dark:c,lit:1});
  const span=s=>{const y=[...s.a,...s.b].map(p=>p[1]),x=[...s.a,...s.b].map(p=>p[0]);return [Math.max(...y)-Math.min(...y),Math.max(...x)-Math.min(...x)]};
  const white=span(f.strips.find(s=>s.col.every(v=>v===1))),eye=f.strips.find(s=>s.col===iris),i=span(eye);
  out[n]={tall:white[0]/white[1],iris:i[0]/white[0],wide:i[1]/i[0],sound:f.strips.every(s=>[...s.a,...s.b].flat().every(Number.isFinite))}}
console.log(JSON.stringify(out));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "figure.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        for name, eye in made.items():
            with self.subTest(name):
                self.assertTrue(eye["sound"])
                self.assertGreater(eye["iris"], 0.75)  # an iris with white all round it stares
        self.assertGreater(made["woman"]["tall"], made["lean"]["tall"])
        self.assertGreater(made["lean"]["tall"], made["broad"]["tall"])
        self.assertGreater(made["wide"]["tall"], made["sharp"]["tall"])

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_power_gives_a_low_wide_stance_that_lets_go_in_the_air(self) -> None:
        script = r"""
(0,eval)(require('fs').readFileSync(process.argv[1],'utf8'));const K=globalThis.KosikaLife,D=Math.PI/180;
const m3=(a,b)=>{const o=[];for(let i=0;i<3;i++)for(let j=0;j<3;j++)o.push(a[i*3]*b[j]+a[i*3+1]*b[3+j]+a[i*3+2]*b[6+j]);return o},ap=(m,p)=>[0,1,2].map(i=>m.r[i*3]*p[0]+m.r[i*3+1]*p[1]+m.r[i*3+2]*p[2]+m.t[i]);
const rot=(x,y,z)=>{const c=v=>Math.cos(v*D),s=v=>Math.sin(v*D);return m3([c(z),-s(z),0,s(z),c(z),0,0,0,1],m3([c(y),0,s(y),0,1,0,-s(y),0,c(y)],[1,0,0,0,c(x),-s(x),0,s(x),c(x)]))};
const parts=[['root','',[0,.95,0]],['chest','root',[0,.1,0]],['head','chest',[0,.5,0]],...['l','r'].flatMap(s=>{const x=s==='l'?1:-1;return [['arm_'+s,'chest',[.235*x,.42,0]],['fore_'+s,'arm_'+s,[0,-.31,0]],['thigh_'+s,'root',[.095*x,-.02,0]],['shin_'+s,'thigh_'+s,[0,-.45,0]],['foot_'+s,'shin_'+s,[0,-.45,0]]]})].map(([name,parent,joint])=>({name,parent,joint}));
const K1=(part,axis,...k)=>({part,axis,keys:k.map(([t,v])=>({t,v}))});
// a guard on nearly straight legs, one fast cut at 2 s, and a leap between 4 s and 5 s
const tracks=[K1('root','py',[0,.91],[4,.91],[4.4,1.5],[4.6,1.5],[5,.91]),K1('thigh_l','x',[0,-24]),K1('shin_l','x',[0,30]),K1('thigh_r','x',[0,14]),K1('shin_r','x',[0,16]),K1('arm_r','x',[0,-60],[2,-150],[2.15,-60]),K1('fore_r','x',[0,-20])];
const value=(part,axis,t,d)=>{const tr=tracks.find(q=>q.part===part&&q.axis===axis);if(!tr)return d;const k=tr.keys;if(t<=k[0].t)return k[0].v;for(let i=1;i<k.length;i++)if(t<=k[i].t)return k[i-1].v+(k[i].v-k[i-1].v)*(t-k[i-1].t)/(k[i].t-k[i-1].t);return k[k.length-1].v};
const plain=t=>{const o={};for(const p of parts){const v=a=>value(p.name,a,t,0),l={r:rot(v('x'),v('y'),v('z')),t:p.name==='root'?[v('px'),value('root','py',t,.95),v('pz')]:p.joint};o[p.name]=p.parent?{r:m3(o[p.parent].r,l.r),t:ap(o[p.parent],l.t)}:l}return o};
const make=(size,who=0)=>K.make({seconds:6,parts,tracks,camera:[{t:0},{t:6}],props:[{kind:'power',at:[who,0],size,t0:0,t1:6}]},value,plain),gap=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
const S=make(1),a=S(1),p=plain(1),up=S(4.5),q=plain(4.5);let slide=0,jolt=0,sound=true,low=9,b=null,c=null;
for(let i=0;i<=84;i++){const P=S(i/24);for(const k in P){sound=sound&&P[k].t.every(Number.isFinite)&&P[k].r.every(Number.isFinite);if(b)jolt=Math.max(jolt,Math.hypot(...P.root.t.map((v,n)=>v-2*c.root.t[n]+b.root.t[n])))}
  for(const f of ['foot_l','foot_r'])slide=Math.max(slide,gap(P[f].t,a[f].t));low=Math.min(low,P.root.t[1]);b=c;c=P}
const yaw=M=>Math.atan2(M.r[2],M.r[8])/D,apart=P=>P.foot_l.t[2]-P.foot_r.t[2];
console.log(JSON.stringify({sound,slide,jolt,drop:p.root.t[1]-a.root.t[1],wider:apart(a)-apart(p),toe:yaw(a.foot_r),heel:Math.abs(a.foot_r.r[5]),hips:yaw(a.root),driven:p.root.t[1]-low,forward:S(2.08).root.t[2]-a.root.t[2],back:S(1.7).root.t[2]-a.root.t[2],
  air:Math.max(...Object.keys(q).map(k=>gap(up[k].t,q[k].t))),again:gap(make(1)(2.1).fore_r.t,S(2.1).fore_r.t),nobody:make(1,3)===plain}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "life.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        self.assertTrue(made["sound"] and made["nobody"])
        self.assertLess(made["slide"], 0.01, "a planted foot moves")
        self.assertLess(made["jolt"], 0.05, "the hips jolt from one frame to the next")
        self.assertGreater(made["drop"], 0.06)
        self.assertGreater(made["wider"], 0.2)
        self.assertLess(made["toe"], -40)  # the back foot is turned out, and its sole is down
        self.assertLess(made["heel"], 0.05)
        self.assertLess(made["hips"], -15)
        self.assertLess(made["back"], -0.02)  # the weight goes back before the cut, and in behind it
        self.assertGreater(made["forward"], 0.04)
        self.assertLess(made["air"], 1e-3, "a leap is held to a stance")
        self.assertLess(made["again"], 1e-9)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_words_shape_the_bone_of_a_face_and_an_ear_is_a_closed_form_on_each_side(self) -> None:
        script = r"""
globalThis.window=globalThis;const fs=require('fs'),path=require('path');
for(const f of ['sculpt.js','figure.js','wardrobe.js'])(0,eval)(fs.readFileSync(path.join(process.argv[1],f),'utf8'));
const F=KosikaFigure,W=t=>KosikaSculpt.words(t+', film'),K=F.SIZE,at=(t,p)=>F.shaped(p.map(v=>v*K),W(t)).map(v=>v/K),plain=W('young man, clean shaven'),out={};
const chin=[0,.02,.085],cheek=[.07,.1,.03],tip=[0,.088,.1045],lip=[.018,.0615,.09],eye=[.034,.118,.09],q=[.03,.08,.07];
out.plain=F.shaped(q,plain)===q&&F.shapeOf(plain).every(v=>v===0);
out.long=chin[1]-at('long face',chin)[1];out.wide=at('wide face',cheek)[0]-cheek[0];out.nose=at('long nose',tip)[2]-tip[2];out.mouth=at('wide mouth',lip)[0]-lip[0];out.eyes=at('wide set eyes',eye)[0]-eye[0];
// every shape, and two at once, can be undone: the paint finds the place on the common head it was made for
let miss=0;for(const k of [...Object.keys(F.SHAPES),'long face, heart face, full lips, wide nose, firm chin']){const l=W(k),p=F.shapeOf(l);if(p.every(v=>v===0))miss=9;
  for(let x=-.08;x<=.08;x+=.02)for(let y=-.01;y<=.25;y+=.02)for(let z=-.1;z<=.1;z+=.04){const s=F.shaped([x*K,y*K,z*K],l),u=F.unshape(s[0]/K,s[1]/K,s[2]/K,p);miss=Math.max(miss,Math.hypot(u[0]-x,u[1]-y,u[2]-z))}}
out.miss=miss;out.neck=Math.hypot(...at('long face, wide face, firm chin',[.05,-.02,0]).map((v,i)=>v-[.05,-.02,0][i]));
const ear=t=>{const e=F.ears(W(t)),n=e.pos.length/3,edges=new Map();for(let i=0;i<e.tri.length;i+=3)for(let k=0;k<3;k++){const a=e.tri[i+k],b=e.tri[i+(k+1)%3];edges.set(a+'>'+b,(edges.get(a+'>'+b)||0)+1)}
  const y=e.pos.filter((_,i)=>i%3===1),x=e.pos.filter((_,i)=>i%3===0);let turned=true;for(const [k,c] of edges)turned=turned&&c===1;
  let outward=0;for(let v=0;v<n/2;v++)if(e.paint[v*2]<-.6&&e.nrm[v*3]>0)outward++;
  return {tall:(Math.max(...y)-Math.min(...y))/K,left:Math.max(...x),right:Math.min(...x),sound:e.pos.every(Number.isFinite)&&e.nrm.every(Number.isFinite),turned,outward}};
out.ear=ear('young man');out.big=ear('young man, big ears').tall;out.pointed=ear('young man, pointed ears').tall;
out.green=W('green eyes, green coat').said.eyes;out.young=!W('young man, grey eyes').said.hair&&!!W('man, grey hair').said.hair;
console.log(JSON.stringify(out));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent)], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        self.assertTrue(made["plain"], "a face with no shape said of it is left as it was")
        for name, least in {"long": 0.004, "wide": 0.004, "nose": 0.004, "mouth": 0.001, "eyes": 0.002}.items():
            with self.subTest(name):
                self.assertGreater(made[name], least)
        self.assertLess(made["miss"], 1e-5)
        self.assertLess(made["neck"], 1e-6, "the neck no longer meets the head")
        ear = made["ear"]
        self.assertTrue(ear["sound"] and ear["turned"])
        self.assertAlmostEqual(ear["left"], -ear["right"], places=9)
        self.assertTrue(0.05 < ear["tall"] < 0.07)  # from the brow to under the nose
        self.assertGreater(ear["outward"], 20)
        self.assertGreater(made["big"], ear["tall"] * 1.1)
        self.assertGreater(made["pointed"], ear["tall"] * 1.15)
        self.assertGreater(made["green"][1], made["green"][0])
        self.assertTrue(made["young"], "grey eyes turned the hair grey")

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_a_cloak_gives_way_before_a_quick_sword(self) -> None:
        script = r"""
const fs=require('fs');(0,eval)(fs.readFileSync(process.argv[1],'utf8'));const C=globalThis.KosikaCloth,I=[1,0,0,0,1,0,0,0,1];
const J={root:[0,.95,0],chest:[0,1.05,0],head:[0,1.55,0],arm_l:[.2,1.47,0],fore_l:[.2,1.16,0],arm_r:[-.2,1.47,0],fore_r:[-.2,1.16,0],thigh_l:[.095,.93,0],shin_l:[.095,.48,0],thigh_r:[-.095,.93,0],shin_r:[-.095,.48,0]};
const pose=()=>Object.fromEntries(Object.entries(J).map(([n,p])=>[n,{r:I,t:p}])),sub=(a,b)=>a.map((v,i)=>v-b[i]),dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],cr=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const hit=(o,e,a,b,c)=>{const E=sub(b,a),G=sub(c,a),d=sub(e,o),p=cr(d,G),k=dot(E,p);if(Math.abs(k)<1e-12)return false;const s=sub(o,a),u=dot(s,p)/k,q=cr(s,E),v=dot(d,q)/k,t=dot(G,q)/k;return u>=0&&v>=0&&u+v<=1&&t>0&&t<1};
// a sword swung across behind the back, its hilt near the body: how many moments it stands in the cloth
const swing=(speed,told)=>{const at=t=>[[(t-.6)*speed,1,-.3],[(t-.6)*speed,.65,-1.2]],m=C.make(C.of('red cloak'),pose,0,[0,-3],1,told?t=>[at(t)]:undefined);let n=0,back=0;
  for(let i=0;i<120;i++){const t=.5+i/600,f=m.at(t)[0],p=k=>[f.p[k*3],f.p[k*3+1],f.p[k*3+2]],[a,b]=at(t);let h=0;for(let r=0;r<f.rows-1&&!h;r++)for(let c=0;c<f.cols-1&&!h;c++){const k=r*f.cols+c;if(hit(a,b,p(k),p(k+1),p(k+f.cols+1))||hit(a,b,p(k),p(k+f.cols+1),p(k+f.cols)))h=1}n+=h}
  const f=m.at(1.6)[0];return [n,Math.min(...f.p.filter((v,i)=>i%3===2))]};
console.log(JSON.stringify([12,25].map(v=>({told:swing(v,true),blind:swing(v,false)}))));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "cloth.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        for cut in json.loads(run.stdout):
            self.assertGreater(cut["blind"][0], 5, "the sword was never in the way")
            self.assertEqual(cut["told"][0], 0, "the sword goes through the cloak")
            self.assertLess(cut["told"][1], -0.3, "and the cloth flies out again after it")

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_shoulders_come_in_and_the_hands_stay_where_the_scene_put_them(self) -> None:
        script = r"""
globalThis.window=globalThis;const fs=require('fs'),path=require('path');for(const f of ['sculpt.js','figure.js'])(0,eval)(fs.readFileSync(path.join(process.argv[1],f),'utf8'));
const F=KosikaFigure,rot=(x,z)=>{const a=Math.cos(x),b=Math.sin(x),c=Math.cos(z),d=Math.sin(z);return [c,-d,0,a*d,a*c,-b,b*d,b*c,a]},ap=(m,p)=>[0,1,2].map(i=>m.r[i*3]*p[0]+m.r[i*3+1]*p[1]+m.r[i*3+2]*p[2]+m.t[i]),far=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
const out=[];for(const [x,z] of [[0,.1],[1.4,.3],[-.8,1.5],[2.9,.2]]){const P={chest:{r:rot(.2,.1),t:[0,1.05,0]}};for(const [s,k] of [['l',1],['r',-1]]){P['arm_'+s]={r:rot(x,z*k),t:ap(P.chest,[.235*k,.42,0])};P['fore_'+s]={r:rot(x+.4,z*k),t:ap(P['arm_'+s],[0,-.31,0])}}
  const Q=F.settle(P,{});for(const s of ['l','r'])out.push({fore:Q['fore_'+s]===P['fore_'+s],elbow:far(ap(Q['arm_'+s],[0,-.31,0]),P['fore_'+s].t),inn:far(Q['arm_'+s].t,P['arm_'+s].t)})}
console.log(JSON.stringify(out));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent)], capture_output=True, text=True, encoding="utf-8", check=True)
        for arm in json.loads(run.stdout):
            self.assertTrue(arm["fore"])
            self.assertLess(arm["elbow"], 1e-6)  # the upper arm still ends at its elbow
            self.assertAlmostEqual(arm["inn"], 0.032, places=6)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_a_cloak_rides_over_a_blade_that_is_held_against_it(self) -> None:
        script = """
require(process.argv[1]);const C=globalThis.KosikaCloth,I=[1,0,0,0,1,0,0,0,1];
const J={root:[0,.95,0],chest:[0,1.05,0],head:[0,1.55,0],arm_l:[.235,1.47,0],arm_r:[-.235,1.47,0],fore_l:[.235,1.16,0],fore_r:[-.235,1.16,0],thigh_l:[.095,.93,0],thigh_r:[-.095,.93,0],shin_l:[.095,.48,0],shin_r:[-.095,.48,0]};
const pose=()=>Object.fromEntries(Object.entries(J).map(([n,p])=>[n,{r:I,t:p}])),A=[-.7,.75,-.2],B=[.7,.75,-.2]; // a sword held level behind the thighs, just where the cloak hangs
const near=bl=>{const m=C.make(C.of('red cloak'),pose,0,[0,0],1,bl),s=m.at(2)[0];let d=9;for(let i=s.cols;i<s.rows*s.cols;i++)d=Math.min(d,Math.hypot(s.p[i*3+1]-A[1],s.p[i*3+2]-A[2]));return d};
console.log(JSON.stringify({held:near(()=>[[A,B]]),none:near(undefined)}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "cloth.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        out = json.loads(run.stdout)
        self.assertGreater(out["held"], 0.03, "the blade goes through the cloak")
        self.assertLess(out["none"], 0.02, "the blade was never in the way")

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_life_shifts_the_weight_and_keeps_the_feet(self) -> None:
        script = r"""
(0,eval)(require('fs').readFileSync(process.argv[1],'utf8'));const K=globalThis.KosikaLife,D=Math.PI/180;
const m3=(a,b)=>{const o=[];for(let i=0;i<3;i++)for(let j=0;j<3;j++)o.push(a[i*3]*b[j]+a[i*3+1]*b[3+j]+a[i*3+2]*b[6+j]);return o},ap=(m,p)=>[0,1,2].map(i=>m.r[i*3]*p[0]+m.r[i*3+1]*p[1]+m.r[i*3+2]*p[2]+m.t[i]);
const rot=(x,y,z)=>{const c=v=>Math.cos(v*D),s=v=>Math.sin(v*D);return m3([c(z),-s(z),0,s(z),c(z),0,0,0,1],m3([c(y),0,s(y),0,1,0,-s(y),0,c(y)],[1,0,0,0,c(x),-s(x),0,s(x),c(x)]))};
const parts=[['root','',[0,.95,0]],['chest','root',[0,.1,0]],['head','chest',[0,.5,0]],...['l','r'].flatMap(s=>{const x=s==='l'?1:-1;return [['arm_'+s,'chest',[.235*x,.42,0]],['fore_'+s,'arm_'+s,[0,-.31,0]],['thigh_'+s,'root',[.095*x,-.02,0]],['shin_'+s,'thigh_'+s,[0,-.45,0]],['foot_'+s,'shin_'+s,[0,-.45,0]]]})].map(([name,parent,joint])=>({name,parent,joint}));
const tracks=[{part:'root',axis:'py',keys:[{t:0,v:.94}]},{part:'arm_r',axis:'x',keys:[{t:0,v:-50},{t:2,v:-50},{t:2.3,v:-80},{t:6,v:-80}]},{part:'thigh_l',axis:'x',keys:[{t:0,v:-10}]},{part:'shin_l',axis:'x',keys:[{t:0,v:16}]}];
const value=(part,axis,t,d)=>{const tr=tracks.find(q=>q.part===part&&q.axis===axis);if(!tr)return d;const k=tr.keys;if(t<=k[0].t)return k[0].v;for(let i=1;i<k.length;i++)if(t<=k[i].t)return k[i-1].v+(k[i].v-k[i-1].v)*(t-k[i-1].t)/(k[i].t-k[i-1].t);return k[k.length-1].v};
const plain=t=>{const o={};for(const p of parts){const v=a=>value(p.name,a,t,0),l={r:rot(v('x'),v('y'),v('z')),t:p.name==='root'?[v('px'),value('root','py',t,.95),v('pz')]:p.joint};o[p.name]=p.parent?{r:m3(o[p.parent].r,l.r),t:ap(o[p.parent],l.t)}:l}return o};
const scene=(props,cut=3)=>({seconds:6,parts,tracks,camera:[{t:0},{t:cut},{t:cut+.004},{t:6}],props}),life=(side,cut)=>K.make(scene([{kind:'life',at:[0,side],size:1,t0:0,t1:6}],cut),value,plain);
const gap=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i])),tilt=M=>Math.asin(M.r[3])/D,L=life(1),R=life(-1),a=L(1),p=plain(1),b=R(1);let slide=0,sound=true;
for(let i=0;i<120;i++){const q=L(i*.05);for(const k in q)sound=sound&&q[k].t.every(Number.isFinite)&&q[k].r.every(Number.isFinite);for(const f of ['foot_l','foot_r'])slide=Math.max(slide,gap(q[f].t,a[f].t))}
const hand=M=>ap(M.fore_r,[0,-.33,0]),pass=[{kind:'letter',at:[0,0],size:1,t0:0,t1:4},{kind:'letter',at:[1,1],size:1,t0:4,t1:6}],H=K.make(scene([{kind:'life',at:[0,1],size:1,t0:0,t1:6},...pass]),value,plain);
tracks.push({part:'root',axis:'z',keys:[{t:0,v:6}]});const stood=life(-1)(1),posed=plain(1);tracks.pop();
const fresh=life(1),apart=life(1,2.2),arm=t=>hand(L(t))[1]-hand(plain(t))[1];
console.log(JSON.stringify({same:K.make(scene([]),value,plain)===plain,sound,slide,stay:gap(a.foot_l.t,p.foot_l.t),left:a.root.t[0]-p.root.t[0],right:b.root.t[0]-p.root.t[0],hips:tilt(a.root),chest:tilt(a.chest),
  again:gap(fresh(4.4).head.t,L(4.4).head.t),held:gap(hand(H(4)),hand(plain(4))),poised:tilt(stood.root),over:Math.abs(stood.root.t[0]-posed.root.t[0]),foot:Math.max(gap(stood.foot_l.t,posed.foot_l.t),gap(stood.foot_r.t,posed.foot_r.t)),late:arm(2.2),cut:gap(hand(apart(2.19)),hand(life(1,5)(2.19)))}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "life.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        self.assertTrue(made["same"])  # a scene that asks for no life is drawn from its tracks alone
        self.assertTrue(made["sound"])
        self.assertLess(made["slide"], 0.002)
        self.assertLess(made["stay"], 0.002)
        self.assertGreater(made["left"], 0.03)
        self.assertLess(made["right"], -0.03)
        self.assertGreater(made["hips"], 2)  # the hips and the chest tilt against each other
        self.assertLess(made["chest"], -1)
        # a pose that has its weight on one leg keeps it there, whichever leg the scene's life would choose
        self.assertGreater(made["poised"], 4)
        self.assertLess(made["over"], 0.02)
        self.assertLess(made["foot"], 0.002)
        self.assertLess(made["again"], 1e-9)  # any frame can be drawn by itself
        self.assertLess(made["held"], 0.002)
        self.assertLess(made["late"], -0.01)  # a raised hand trails the pose
        self.assertGreater(made["cut"], 1e-4)  # and what is past a cut is not felt before it

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_a_voice_is_the_same_every_time_and_puts_each_sound_in_its_place(self) -> None:
        script = r"""
const fs=require('fs');for(const f of process.argv.slice(1))(0,eval)(fs.readFileSync(f,'utf8'));const S=globalThis.KosikaVoice,R=24000;
const line=(hz,tract,ps)=>{let t=0;const phones=ps.map(([p,dur])=>{const o={p,t,dur,up:0};t+=dur;return o});return {words:'x',hz,tract,age:0,t:.5,dur:t,gain:.8,pan:0,phones}};
// how strong a band is, over a stretch of time
const band=(x,a,b,lo,hi)=>{let s=0,n=0;const i0=a*R|0,N=(b-a)*R|0;for(let f=lo;f<=hi;f+=20){let c=0,d=0;for(let i=0;i<N;i++){const w=2*Math.PI*f*i/R,h=.5-.5*Math.cos(2*Math.PI*i/N);c+=x[i0+i]*Math.cos(w)*h;d+=x[i0+i]*Math.sin(w)*h}s+=c*c+d*d;n++}return s/n/N/N};
const ee=S.speak(line(120,1,[['IY1',.4]]),R),ah=S.speak(line(120,1,[['AA1',.4]]),R),see=S.speak(line(120,1,[['S',.2],['IY1',.3]]),R),pap=S.speak(line(120,1,[['AA1',.2],['P',.14],['AA1',.2]]),R),again=S.speak(line(120,1,[['IY1',.4]]),R);
const pitch=x=>{let best=0,at=0;for(let L=R/320|0;L<R/80;L++){let s=0;for(let i=0;i<4000;i++)s+=x[4000+i]*x[4000+i+L];if(s>best){best=s;at=L}}return R/at};
const plan={seconds:2,sounds:[],lines:[line(120,1,[['AA1',.4]])]},film=globalThis.KosikaSound.render(plan,R),loud=(x,a,b)=>{let s=0;for(let i=a*R|0;i<b*R;i++)s+=x[i]*x[i];return Math.sqrt(s/((b-a)*R))};
console.log(JSON.stringify({same:ee.every((v,i)=>v===again[i]),sound:[ee,ah,see,pap].every(x=>x.every(v=>Number.isFinite(v)&&Math.abs(v)<=1)),
  ee:band(ee,.1,.3,2000,2400)/band(ee,.1,.3,900,1300),ah:band(ah,.1,.3,2000,2400)/band(ah,.1,.3,900,1300),hiss:band(see,.05,.17,4500,6500)/band(see,.05,.17,300,1500),
  shut:loud(pap,.225,.26)/loud(pap,.08,.16),low:pitch(ah),high:pitch(S.speak(line(210,.86,[['AA1',.4]]),R)),before:loud(film.left,.1,.45),during:loud(film.left,.6,.8)}));
"""
        here = Path(sp.PLAYER).parent
        run = subprocess.run(["node", "-e", script, str(here / "voice.js"), str(here / "sound.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        self.assertTrue(made["same"])
        self.assertTrue(made["sound"])
        self.assertGreater(made["ee"], 2)  # "ee" rings near 2,200 Hz and "ah" near 1,100
        self.assertLess(made["ah"], 0.5)
        self.assertGreater(made["hiss"], 3)  # an s is all up high
        self.assertLess(made["shut"], 0.1)  # the lips are shut before a p bursts
        self.assertAlmostEqual(made["low"], 120, delta=6)
        self.assertAlmostEqual(made["high"], 210, delta=10)
        self.assertLess(made["before"], 0.001)  # the line waits for its time
        self.assertGreater(made["during"], 0.05)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_the_mouth_purses_and_spreads_with_the_words(self) -> None:
        script = r"""
globalThis.window=globalThis;(0,eval)(require('fs').readFileSync(process.argv[1],'utf8'));
const wide=w=>{const F=KosikaFigure.face({blink:0,smile:0,brow:0,open:.3,wide:w,look:{},white:[1,1,1],iris:[0,0,0],pupil:[0,0,0],ink:[0,0,0],hair:[0,0,0],skin:[1,1,1],dark:[0,0,0]});
  return Math.max(...F.lines.filter(l=>l.pts.length>10&&l.pts.every(p=>p[1]<.09)).map(l=>l.pts[l.pts.length-1][0]-l.pts[0][0]))};
console.log(JSON.stringify([wide(-1),wide(0),wide(undefined),wide(1)]));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "figure.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        oo, rest, unsaid, ee = json.loads(run.stdout)
        self.assertLess(oo, rest * 0.7)
        self.assertGreater(ee, rest * 1.1)
        self.assertEqual(rest, unsaid)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_a_sound_plan_plays_the_same_every_time_and_on_time(self) -> None:
        script = r"""
(0,eval)(require('fs').readFileSync(process.argv[1],'utf8'));const K=globalThis.KosikaSound,rate=16000;
const s=(kind,t,dur,hz,gain=.5,curve=[])=>({kind,t,dur,hz,from:0,gain,pan:0,curve}),play=q=>K.render({seconds:3,sounds:q},rate),level=(f,a,b)=>{let e=0;for(let i=a*rate|0;i<b*rate;i++)e+=f.left[i]**2;return Math.sqrt(e/((b-a)*rate))};
const heard={};for(const q of [s('wind',0,3,420,.5,[{t:0,v:.5}]),s('cloth',0,3,9,.5,[{t:0,v:.5}]),s('flutter',0,3,17),s('step',1,.2,105),s('thud',1,.9,62),s('paper',1,.5,0),s('clash',1,1,1180),s('drone',1,1.5,147),s('flute',1,1,440),s('string',1,1,440),s('bell',1,1,880),s('drum',1,.7,73)]){const f=play([q]);heard[q.kind]=[level(f,.3,.95),level(f,1,1.4),f.left.every(Number.isFinite)&&f.right.every(v=>Math.abs(v)<=1)]}
const both=[s('wind',0,3,420,.3,[{t:0,v:.4}]),s('flute',1,1,440)],a=play(both),b=play(both),w=K.wav(a);
console.log(JSON.stringify({heard,same:a.left.every((v,i)=>v===b.left[i]),bytes:w.length,head:String.fromCharCode(...w.slice(0,4)),quiet:level(play([]),0,3)}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "sound.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        for kind, (before, during, sound) in made["heard"].items():
            self.assertTrue(sound, kind)
            self.assertGreater(during, 0.01, kind)
            if kind not in ("wind", "cloth", "flutter"):
                self.assertLess(before, 1e-6, kind)  # nothing is heard before its time
        self.assertTrue(made["same"])
        self.assertEqual((made["head"], made["bytes"], made["quiet"]), ("RIFF", 44 + 3 * 16000 * 4, 0))

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_fingers_spread_close_and_point_and_a_hand_on_a_hilt_stays_shut(self) -> None:
        script = r"""
const fs=require('fs');global.window={};(0,eval)(fs.readFileSync(process.argv[1],'utf8'));
const F=window.KosikaFigure,I=[1,0,0,0,1,0,0,0,1],up=[1,0,0,0,-1,0,0,0,-1],body=(arm,fore)=>({chest:{r:I,t:[0,0,0]},arm_l:{r:arm,t:[0,0,0]},arm_r:{r:arm,t:[0,0,0]},fore_l:{r:fore,t:[0,0,0]},fore_r:{r:fore,t:[0,0,0]}});
const tip=(hand,point,s='l',i=3)=>{const P=F.hands(body(I,I),{l:[hand,point],r:[hand,point]}),m=P['f'+s+i+'b'];return [-m.r[1]*.038+m.t[0],-m.r[4]*.038+m.t[1],-m.r[7]*.038+m.t[2]]};
const P=F.hands(body(I,I),{l:[.4,0],r:[.4,0]}),square=Object.keys(P).filter(k=>k[0]==='f'&&k.length===4).every(k=>{const r=P[k].r;return [0,1,2].every(i=>Math.abs(Math.hypot(r[i],r[3+i],r[6+i])-1)<1e-6)});
const shares=[];for(let y=-.40;y<-.2;y+=.01)for(let z=-.06;z<.09;z+=.01){const q=F.handSkin('l',[0,y,z]);shares.push(q[2]>=0&&q[2]<=1&&(F.HANDS.includes(q[0])||q[0]==='fore_l'))}
console.log(JSON.stringify({flat:tip(-1,0),fist:tip(1,0),point:tip(1,1),left:tip(.5,0),right:tip(.5,0,'r'),square,skin:shares.every(Boolean),rest:F.handOf(body(I,I),'l',false),hilt:F.handOf(body(I,I),'r',true),thrown:F.handOf(body(up,up),'l',false),guard:F.handOf(body(I,up),'l',false)}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "figure.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        self.assertTrue(made["square"])  # joints turn and never stretch
        self.assertTrue(made["skin"])
        self.assertLess(made["flat"][1], -0.37)  # a flat hand reaches down past the knuckles
        self.assertGreater(made["fist"][1], -0.34)  # a fist brings the fingertip back to the palm
        self.assertLess(made["point"][1], -0.37)  # pointing keeps the index finger out of the fist
        self.assertAlmostEqual(made["left"][0], -made["right"][0], places=6)
        self.assertEqual([made["rest"][0], made["hilt"][0], made["thrown"][0], made["guard"][0]], [0, 1, -1, 1])

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_dust_in_the_film_styles_is_puffs_that_spread_rise_and_end(self) -> None:
        page = Path(sp.PLAYER).read_text(encoding="utf-8")
        made = page[page.index("function dustPuffs(") : page.index("function swordTrails(")]
        script = made + r"""
const V={sub:(a,b)=>a.map((v,i)=>v-b[i]),add:(a,b)=>a.map((v,i)=>v+b[i]),mul:(a,k)=>a.map(v=>v*k),len:a=>Math.hypot(...a),norm:a=>V.mul(a,1/(Math.hypot(...a)||1)),cross:(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]};
const hash=n=>{const s=Math.sin(n*127.1)*43758.5453;return s-Math.floor(s)},cam={eye:[4,1,0],look:[0,1,0]},props=[{kind:'dust',at:[0,1,1],t0:2,t1:3}];
const at=t=>{const d=dustPuffs(props,t,cam);let wide=0,ages=[],near=[];for(let i=0;i<d.length;i+=36){wide=Math.max(wide,Math.abs(d[i+2]-1));ages.push(d[i+5]%1);near.push(Math.hypot(4-(d[i]+d[i+12])/2,1-(d[i+1]+d[i+13])/2,(d[i+2]+d[i+14])/2))}
  return {n:d.length/36,wide,age:Math.max(0,...ages),sorted:near.every((v,i)=>!i||v<=near[i-1]+1e-4),whole:d.every(isFinite)}};
console.log(JSON.stringify([1.9,2.1,2.8,3.1].map(at)));
"""
        run = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", check=True)
        before, early, late, after = json.loads(run.stdout)
        self.assertEqual([before["n"], early["n"], late["n"], after["n"]], [0, 18, 18, 0])
        self.assertTrue(early["whole"] and late["whole"] and early["sorted"] and late["sorted"])
        self.assertGreater(late["wide"], early["wide"])
        self.assertTrue(early["age"] < late["age"] < 1)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_hair_grows_from_the_scalp_in_fine_blades_and_never_over_the_eyes(self) -> None:
        script = r"""
const fs=require('fs'),path=require('path'),dir=process.argv[1];global.window={KosikaPainted:{shapes:()=>[],hair:()=>[]}};
for(const f of ['sculpt.js','figure.js'])(0,eval)(fs.readFileSync(path.join(dir,f),'utf8'));
const S=window.KosikaSculpt,F=window.KosikaFigure,Z=F.SIZE,out={};
for(const cut of ['spiky hair','short hair','long hair','braid','topknot','turban','bald']){const look=S.words('film, anime, '+cut),h=F.strands(look),n=h.pos.length/3,ring=6;
  let eyes=0,far=0,thick=0,free=1,whole=[h.pos,h.nrm,h.ao,h.loose,h.along].every(a=>a.every(isFinite))&&h.tri.every(i=>i>=0&&i<n);
  for(let v=0;v<n;v++){const [x,y,z]=[0,1,2].map(k=>h.pos[v*3+k]/Z);if(Math.abs(x)>.020&&Math.abs(x)<.050&&y>.112&&y<.128&&z>.07)eyes++;
    if(h.along[v*2+1]===0){far=Math.max(far,F.head(x*Z,y*Z,z*Z,look)[0]);free=Math.min(free,h.loose[v*2+1]===0?1:0)}
    if(v%ring===0)for(let k=1;k<ring;k++)thick=Math.max(thick,Math.hypot(...[0,1,2].map(q=>h.pos[v*3+q]-h.pos[(v+k)*3+q])))}
  out[cut]={n,eyes,far,thick,held:free,whole,same:JSON.stringify(F.strands(look))===JSON.stringify(h)}}
console.log(JSON.stringify(out));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent)], capture_output=True, text=True, encoding="utf-8", check=True)
        got = json.loads(run.stdout)
        self.assertEqual(got.pop("bald")["n"], 0)
        for cut, hair in got.items():
            self.assertTrue(hair["whole"] and hair["same"], cut)  # the same head grows the same hair every time
            self.assertEqual(hair["eyes"], 0, cut)
            self.assertEqual(hair["held"], 1, cut)  # a root does not swing
            self.assertLess(hair["thick"], 0.035, cut)  # a blade is never a rope: it is under half as wide as the round locks it took the place of
            self.assertLess(hair["n"], 45000, cut)
            if cut not in ("topknot", "braid"):  # the knot's tail and the plait start clear of the skull
                self.assertLess(hair["far"], 0.03, cut)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_modern_clothes_come_from_words_and_every_garment_is_cut_whole(self) -> None:
        script = r"""
const fs=require('fs'),path=require('path'),dir=process.argv[1];global.window={KosikaPainted:{shapes:()=>[],hair:()=>[]}};
for(const f of ['sculpt.js','figure.js','wardrobe.js'])(0,eval)(fs.readFileSync(path.join(dir,f),'utf8'));
const S=window.KosikaSculpt,W=window.KosikaWardrobe,p=(name,parent,joint)=>({name,parent,joint});
const parts=[p('root','',[0,.95,0]),p('chest','root',[0,.1,0]),p('head','chest',[0,.5,0])];
for(const [s,x] of [['l',1],['r',-1]])parts.push(p('arm_'+s,'chest',[.235*x,.42,0]),p('fore_'+s,'arm_'+s,[0,-.31,0]),p('thigh_'+s,'root',[.095*x,-.02,0]),p('shin_'+s,'thigh_'+s,[0,-.45,0]),p('foot_'+s,'shin_'+s,[0,-.45,0]));
const made={};for(const [k,w] of Object.entries(JSON.parse(process.argv[2]))){const b=S.build(parts,{costume:'jacket',step:.016,look:'film, '+w}),mats=new Set(b.mat),codes=new Set();let whole=true,front=0,low=9;
  for(let v=0;v<b.verts;v++){codes.add(b.cloth[v*3+2]);if(!(b.wgt[v]>=0&&b.wgt[v]<=1)||b.bone[v*2]<0||b.bone[v*2+1]<0||!isFinite(b.pos[v*3]))whole=false;low=Math.min(low,b.pos[v*3+1]);
    if(b.mat[v]===7&&Math.abs(b.pos[v*3])<.03&&b.pos[v*3+1]>1.2&&b.pos[v*3+1]<1.3&&b.pos[v*3+2]>.05)front++}
  made[k]={whole,front,mats:[...mats],codes:[...codes],verts:b.verts}}
const said=t=>S.words(t).said,none=['anime, young man, spiky hair, no jewellery','warrior, red cloth, jeans','anime, young woman, long hair, satchel'].map(t=>S.words(t).wear||null);
console.log(JSON.stringify({made,none,grey:said('man, short hair, grey trousers').hair||null,old:!!said('elder, grey trousers').hair,yellow:said('yellow bomber jacket, white t shirt').coat,white:said('yellow bomber jacket, white t shirt').shirt,DYE:W.DYE}));
"""
        fits = {
            "jacket": "yellow bomber jacket, white t shirt, jeans, red trainers, headphones",
            "closed": "teal hoodie, black trousers, trainers",
            "coat": "tan overcoat, black t shirt, trousers, scarf, watch",
            "kurta": "indigo kurta, cream trousers",
            "dress": "woman, crimson dress, trainers",
            "shirt": "white t shirt, wide trousers, chain",
            "uniform": "navy blazer, white shirt, crimson tie, grey trousers, loafers",
            "skirted": "woman, navy blazer, white shirt, crimson tie, grey pleated skirt, knee socks",
        }
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent), json.dumps(fits)], capture_output=True, text=True, encoding="utf-8", check=True)
        got = json.loads(run.stdout)
        for name, body in got["made"].items():
            self.assertTrue(body["whole"], name)  # every point follows a part that exists, by a share from 0 to 1
            self.assertGreater(body["verts"], 1500, name)
            self.assertIn(1, body["mats"], name)
        self.assertEqual(got["none"], [None, None, None])  # older figures and warriors keep their own clothes
        self.assertGreater(got["made"]["jacket"]["front"], 0)  # an open jacket shows the shirt
        self.assertEqual(got["made"]["closed"]["front"], 0)
        for name in ("uniform", "skirted"):
            self.assertIn(23, got["made"][name]["codes"], name)  # the tie
            self.assertIn(19, got["made"][name]["codes"], name)  # the shirt, in the blazer's opening
        self.assertIn(24, got["made"]["skirted"]["codes"])  # pleats
        self.assertNotIn(13, got["made"]["skirted"]["codes"])  # and no trousers under them
        self.assertIn(16, got["made"]["coat"]["codes"])  # a coat, a kurta and a dress hang below the waist
        self.assertNotIn(3, got["made"]["dress"]["mats"])
        self.assertIsNone(got["grey"])  # grey trousers do not turn the hair grey
        self.assertTrue(got["old"])
        self.assertEqual([got["yellow"], got["white"]], [got["DYE"]["yellow"], got["DYE"]["white"]])

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_a_hand_bends_at_its_wrist_and_each_finger_answers_alone(self) -> None:
        script = r"""
const fs=require('fs');global.window={};(0,eval)(fs.readFileSync(process.argv[1],'utf8'));
const F=window.KosikaFigure,I=[1,0,0,0,1,0,0,0,1],body=()=>Object.fromEntries(['chest','arm_l','arm_r','fore_l','fore_r'].map(n=>[n,{r:I,t:[0,0,0]}]));
const tip=(more,i,s='l',hand=1)=>{const m=F.hands(body(),{l:[hand,0,more],r:[hand,0,more]})['f'+s+i+'b'];return [-m.r[1]*.038+m.t[0],-m.r[4]*.038+m.t[1],-m.r[7]*.038+m.t[2]]},O=[0,0,0,0,0,0];
console.log(JSON.stringify({shut:[0,1,2].map(i=>tip(O,i)[1]),middle:[0,1,2].map(i=>tip([1,0,0,0,0,0],i)[1]),little:[0,1,2].map(i=>tip([0,0,1,0,0,0],i)[1]),thumb:[tip(O,4)[2],tip([0,0,0,1,0,0],4)[2]],bow:tip([0,0,0,0,1,0],2,'l',0),back:tip([0,0,0,0,-1,0],2,'l',0),mirror:tip([0,0,0,0,1,0],2,'r',0),tilt:[tip([0,0,0,0,0,1],2,'l',0)[2],tip([0,0,0,0,0,-1],2,'l',0)[2]]}));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "figure.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        got = json.loads(run.stdout)
        self.assertLess(got["middle"][2], -0.37)  # the middle finger is out, and the other two stay shut
        self.assertEqual(got["middle"][:2], got["shut"][:2])
        self.assertLess(got["little"][0], got["shut"][0] - 0.03)
        self.assertEqual(got["little"][1:], got["shut"][1:])
        self.assertGreater(got["thumb"][1], got["thumb"][0] + 0.03)
        self.assertLess(got["bow"][0], -0.05)  # toward the palm, which faces the body
        self.assertGreater(got["back"][0], 0.05)
        self.assertAlmostEqual(got["bow"][0], -got["mirror"][0], places=6)
        self.assertGreater(got["tilt"][0], got["tilt"][1] + 0.08)  # toward the thumb, and away

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_the_figure_is_built_in_proportion(self) -> None:
        script = r"""
const fs=require('fs');global.window={};(0,eval)(fs.readFileSync(process.argv[1],'utf8'));
const F=window.KosikaFigure,out={};for(const [n,l] of Object.entries({plain:{},lean:{bulk:-.6},broad:{bulk:1},woman:{woman:true}}))out[n]=F.measure(l);
const ball=F.build({}).trunk;out.form=[F.loftAt(ball,0,.2,0),F.loftAt(ball,.5,.2,0),F.loftAt(ball,0,.2,-.5)];
console.log(JSON.stringify(out));
"""
        run = subprocess.run(["node", "-e", script, str(Path(sp.PLAYER).parent / "figure.js")], capture_output=True, text=True, encoding="utf-8", check=True)
        made = json.loads(run.stdout)
        for name in ("plain", "lean", "broad", "woman"):
            m = made[name]
            with self.subTest(name):
                self.assertTrue(7.2 < m["heads"] < 8.2, m["heads"])
                self.assertGreater(m["shoulders"], 1.6 * m["waist"])  # the rule std/puppet2d.kos holds its heroes to
                self.assertGreater(m["hips"], 1.08 * m["waist"])
                self.assertGreater(m["chest"], 1.2 * m["middle"])  # the ribs are deeper than the waist
                self.assertGreater(m["seat"], 1.4 * m["small"])  # the side view is a curve, not a post
                self.assertGreater(m["calf"], 1.5 * m["ankle"])
                self.assertTrue(0.012 < m["nose"] < 0.03, m["nose"])  # it stands clear of the lips
                self.assertLess(m["jaw"], 0.9)  # and the face narrows to the chin
        self.assertGreater(made["woman"]["hips"] / made["woman"]["waist"], made["plain"]["hips"] / made["plain"]["waist"])
        self.assertGreater(made["broad"]["jaw"], made["lean"]["jaw"])
        self.assertTrue(0.25 < made["plain"]["shoulders"] / 1.8 < 0.28, made["plain"]["shoulders"])  # a person's are about .27 of the height
        self.assertLess(made["woman"]["shoulders"], made["plain"]["shoulders"])
        self.assertLess(made["plain"]["shoulders"] + 0.05, made["broad"]["shoulders"])
        self.assertLess(made["form"][0], 0)  # inside a form, and outside it to the side and behind
        self.assertGreater(min(made["form"][1:]), 0.2)

    def test_a_scene_that_does_not_build_is_not_kept(self) -> None:
        scene = sp.open_shot("first_short")["scene"]
        del scene["camera"]
        with self.assertRaises(sp.SoftwareError):
            sp.save_shot("broken", scene)
        self.assertFalse(any(self.home.glob("broken*")))

    def test_the_critic_asks_free_vision_models_in_turn_and_keeps_their_notes(self) -> None:
        frame = "data:image/jpeg;base64,AAAA"
        asked: list[str] = []

        def model(url, body, key, timeout):
            asked.append(body["model"])
            if len(asked) == 1:
                raise OSError("busy")
            return "Notes:\n- The rival's weight is on his back foot, so the cut has no drive.\n- Kiran's sword reads clearly against the sky."

        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "test"}), mock.patch.object(sp, "_local_vision_models", return_value=[]):
            got = sp.critic(frame, model)
        self.assertEqual(asked, list(sp.CRITIC_MODELS[:2]))
        self.assertEqual(got["model"], sp.CRITIC_MODELS[1])
        self.assertEqual(len(got["notes"]), 2)
        self.assertTrue(got["notes"][0].startswith("The rival's weight"))
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}), mock.patch.object(sp, "_local_vision_models", return_value=[]):
            with self.assertRaises(sp.SoftwareError):
                sp.critic(frame, model)
        with self.assertRaises(sp.SoftwareError):
            sp.critic("not a picture", model)

    def test_saving_checks_each_sword_and_a_hit_needs_an_impact(self) -> None:
        scene = sp.open_shot("exchange")["scene"]
        self.assertEqual(sp.save_shot("planned", scene)["problems"], [])
        scene["props"] = [p for p in scene["props"] if p["kind"] != "impact"]
        found = sp.save_shot("unplanned", scene)["problems"]
        self.assertTrue(any("blade passes through" in f for f in found), found)

    def test_the_crew_writes_with_free_models_in_turn_and_kosika_keys_the_beats(self) -> None:
        scene = sp.open_shot("standoff")["scene"]
        tried: list[str] = []

        def run(workflow, ask, model=None, timeout=420):
            tried.append(workflow + ":" + (model[1] if model else ""))
            if workflow == "writer" and len(tried) == 1:
                return None, "busy"
            if workflow == "writer":
                return {"beats": [{"text": "the rival thrusts, Kiran ducks", "moves": 2, "seconds": 0.8, "unknown": []}], "dropped": [], "problems": []}, ""
            return {"beats": [], "scene": ask["ask"]["scene"], "problems": []}, ""

        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "test", "OPENROUTER_API_KEY": "test"}), mock.patch.object(sp, "_crew_run", side_effect=run):
            got = sp.crew("writer", {"idea": "Kiran is ambushed and wins", "scene": scene, "at": 1})
            self.assertEqual(got["model"], sp.WRITER_MODELS[1][1])
            self.assertEqual(tried, ["writer:" + sp.WRITER_MODELS[0][1], "writer:" + sp.WRITER_MODELS[1][1]])
            self.assertEqual(sp.crew("animator", {"beats": ["the rival thrusts"], "at": 1, "scene": scene})["problems"], [])
            with self.assertRaises(sp.SoftwareError):
                sp.crew("writer", {"idea": "", "scene": scene})
            with self.assertRaises(sp.SoftwareError):
                sp.crew("animator", {"beats": [], "scene": scene})
            with self.assertRaises(sp.SoftwareError):
                sp.crew("director", {"scene": scene})

    def test_the_rigger_runs_in_kosika_on_a_real_shot(self) -> None:
        got = sp.crew("rigger", {"scene": sp.open_shot("standoff")["scene"]})
        self.assertEqual(len(got["figures"]), 2 + 16)

    def test_a_crowd_shot_saves_and_kosika_checks_every_member(self) -> None:
        scene = sp.open_shot("standoff")["scene"]
        for tr in scene["tracks"]:
            if tr["part"].startswith("crowd") and tr["part"].endswith(".root") and tr["axis"] == "pz":
                tr["keys"] = [{"t": k["t"], "v": k["v"] - 0.5} for k in tr["keys"]]
        records: list[int] = []
        run = subprocess.run

        def measured(*args, **kwargs):
            done = run(*args, **kwargs)
            records.append((Path(kwargs["cwd"]) / "run_trace.jsonl").stat().st_size)
            return done

        with mock.patch.object(sp.subprocess, "run", measured):
            saved = sp.save_shot("crowd_moved", scene)
        # the record is held in memory while the shot builds; at 1 GB it took over 5 GB and a smaller computer stopped it
        self.assertEqual([size < 100_000_000 for size in records], [True], records)
        self.assertEqual(saved["problems"], [])
        self.assertEqual(sum(1 for p in saved["scene"]["parts"] if p["name"].endswith(".root")), 17)

    def test_the_kosi_bar_keys_a_beat_in_words_and_hands_back_what_it_cannot_read(self) -> None:
        scene = sp.open_shot("exchange")["scene"]
        made = sp.beat("Kiran kneels, and the moon rises", 6.0, scene)
        steps = made["plan"]["steps"]
        self.assertEqual([(s["who"], s["name"]) for s in steps], [("", "kneel")])
        self.assertEqual(made["plan"]["unknown"], ["the moon rises"])
        self.assertEqual(made["problems"], [])
        self.assertNotEqual(made["scene"]["tracks"], scene["tracks"])
        with self.assertRaises(sp.SoftwareError):
            sp.beat("   ", 0, scene)


if __name__ == "__main__":
    unittest.main()
