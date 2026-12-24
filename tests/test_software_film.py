"""Films joined from several shots: the beats found in a track, what is on the
screen at a moment, and one soundtrack from the shots and the music."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

SOFTWARE = Path(__file__).resolve().parents[1] / "software"


def node(script: str, *files: str) -> dict:
    load = "for(const f of process.argv.slice(1))(0,eval)(require('fs').readFileSync(f,'utf8'));"
    run = subprocess.run(
        ["node", "-e", load + script, *(str(SOFTWARE / f) for f in files)],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return json.loads(run.stdout)


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class SoftwareFilmTest(unittest.TestCase):
    def test_beats_are_found_in_even_and_hand_played_music_and_not_in_noise(self) -> None:
        made = node(r"""
const R=22050;let seed=1;const rnd=()=>{seed=(seed*16807)%2147483647;return seed/2147483647*2-1};
// a drum on each beat, a softer one between, and a tempo that wanders by `wob`
const song=(bpm,wob)=>{const x=new Float32Array(R*16),beats=[];let t=.4,k=0;const hit=(at,hz,g)=>{for(let i=0;i<R*.3;i++){const j=Math.round(at*R)+i;if(j<x.length)x[j]+=g*Math.sin(2*Math.PI*hz*i/R)*Math.exp(-i/R/.08)*Math.min(1,i/60)}};
  while(t<15.6){const p=60/bpm*(1+wob*Math.sin(k*.35));beats.push(t);hit(t,k%2?190:70,.7);hit(t+p/2,900,.1);t+=p;k++}for(let i=0;i<x.length;i++)x[i]+=.01*rnd();return {x,beats}};
const far=(found,beats)=>Math.max(...beats.map(b=>Math.min(...found.map(f=>Math.abs(f-b)))));
const even=song(120,0),hand=song(92,.03),a=KosikaBeat.find(even.x,R,0),b=KosikaBeat.find(hand.x,R,0),slow=KosikaBeat.find(even.x,R,60);
console.log(JSON.stringify({bpm:[a.bpm,b.bpm,slow.bpm],far:[far(a.beats,even.beats),far(b.beats,hand.beats)],noise:KosikaBeat.find(new Float32Array(R*10).map(rnd),R,0).beats.length,silence:KosikaBeat.find(new Float32Array(R*10),R,0).beats.length,short:KosikaBeat.find(new Float32Array(100),R,0).beats.length}));
""", "beat.js")
        self.assertAlmostEqual(made["bpm"][0], 120, delta=1)
        self.assertAlmostEqual(made["bpm"][1], 92, delta=2)
        self.assertAlmostEqual(made["bpm"][2], 60, delta=2)  # a hint picks the half tempo
        self.assertLess(max(made["far"]), 0.03)  # every beat, to within a frame
        self.assertEqual((made["noise"], made["silence"], made["short"]), (0, 0, 0))

    def test_each_join_shows_the_right_pictures_and_no_frame_is_left_out(self) -> None:
        made = node(r"""
const clip=(at,from,to,tail,join,over)=>({file:'a',at,from,to,tail,join,over,gain:1,hit:-1}),film={fps:24,seconds:8,open:0,close:1,titles:[{words:'X',t:1,dur:1,place:'low'}],
  clips:[clip(0,1,3,0,'cut',0),clip(2,0,2,.5,'cut',0),clip(4,5,6,0,'dissolve',.5),clip(5,0,1,0,'black',1),clip(6,0,2,0,'flash',.5)]},at=t=>KosikaFilm.at(film,t);
const W=8,H=4,fill=v=>new Uint8Array(W*H*3).fill(v),px=t=>[...KosikaFilm.paint(new Uint8Array(W*H*3),W,H,at(t),fill(200),fill(100))][0];
const wipe={...at(4.25),join:'wipe'},w=KosikaFilm.paint(new Uint8Array(W*H*3),W,H,wipe,fill(200),fill(100));
const frames=[...Array(192)].map((_,f)=>at(f/24)).filter(n=>n.main.clip===0||n.main.clip===1).map(n=>n.main.clip*1000+Math.round(n.main.t*24));
console.log(JSON.stringify({cut:[at(47/24).main,at(2).main],mid:at(4.25),after:at(4.5).under,px:[px(3),px(4.25),px(5),px(6)],wipe:[w[0],w[w.length-1]],dark:[at(4.75).dark,at(5).dark,at(5.5).dark],white:[at(6).white,at(6.5).white],end:at(191/24).close,title:[at(.9).titles.length,at(1.5).titles[0].alpha,at(2).titles.length],frames}));
""", "film.js")
        self.assertEqual((made["cut"][0]["clip"], made["cut"][1]), (0, {"clip": 1, "t": 0}))
        self.assertEqual(made["mid"]["under"], {"clip": 1, "t": 2.25})
        self.assertAlmostEqual(made["mid"]["mix"], 0.5)
        self.assertIsNone(made["after"])
        self.assertEqual(made["px"][:3], [200, 150, 0])
        self.assertGreater(made["px"][3], 240)
        self.assertLess(made["wipe"][0], made["wipe"][1])  # the new shot comes in from the right
        self.assertGreater(made["dark"][0], 0.4)
        self.assertEqual(made["dark"][1:], [1, 0])
        self.assertEqual(made["white"], [0.9, 0])
        self.assertEqual(made["end"], 1)
        self.assertEqual(made["title"], [0, 1, 0])
        self.assertEqual(made["frames"], [*range(24, 72), *range(1000, 1048)])

    def test_music_steps_back_for_words_and_a_shot_is_heard_only_in_its_place(self) -> None:
        made = node(r"""
const R=8000,tone=(hz,s)=>{const v=new Float32Array(R*s).map((_,i)=>.3*Math.sin(2*Math.PI*hz*i/R));return {left:v,right:v}},film={fps:24,seconds:8,close:.5,music:{gain:1},
  clips:[{file:'a',at:0,from:0,to:4,tail:0,join:'cut',over:0,gain:0},{file:'b',at:4,from:1,to:5,tail:0,join:'cut',over:0,gain:1}]};
const level=(s,a,b)=>{let e=0;for(let i=a*R|0;i<b*R;i++)e+=s.left[i]**2;return Math.sqrt(e/((b-a)*R))},quiet=n=>({left:new Float32Array(R*n),right:new Float32Array(R*n)});
const m=KosikaFilm.mix(film,{a:tone(300,8),b:quiet(8)},{...tone(200,20),from:3},[{t:5,dur:1}],R),s=KosikaFilm.mix(film,{a:tone(300,8),b:tone(300,8)},null,[],R),none=KosikaFilm.mix(film,{},null,[],R),loud=KosikaFilm.mix(film,{b:{left:tone(300,8).left.map(v=>v*40),right:tone(300,8).left}},null,[],R);
console.log(JSON.stringify({open:level(m,1,3),said:level(m,5.1,5.9),shot:[level(s,0,3.8),level(s,4.3,7)],none:level(none,0,8),end:Math.abs(m.left[m.left.length-1]),top:loud.left.reduce((a,v)=>Math.max(a,Math.abs(v)),0)}));
""", "film.js")
        self.assertLess(made["said"], made["open"] * 0.4)
        self.assertGreater(made["said"], made["open"] * 0.2)
        self.assertEqual(made["shot"][0], 0)  # gain 0 is silence
        self.assertGreater(made["shot"][1], 0.05)
        self.assertEqual((made["none"], made["end"]), (0, 0))
        self.assertLessEqual(made["top"], 0.97)

    def test_the_lettering_says_which_words_it_can_set(self) -> None:
        made = node("console.log(JSON.stringify(['MADE WITH KOSIKA','A LETTER|FOR BHANU','कोशिका','WHY?'].map(KosikaLettering.has)));", "lettering.js")
        self.assertEqual(made, [True, True, False, False])


if __name__ == "__main__":
    unittest.main()
