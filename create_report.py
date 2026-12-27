"""Create the portfolio PDF from the saved EV experiment."""
import json
from pathlib import Path
import sys

from PIL import Image
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ROOT=Path(__file__).resolve().parent
OUT=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"EV_Charging_Study_Revised.pdf"
DATA=json.loads((ROOT/"data"/"results.json").read_text())
R={(r["start"],r["case"],r["policy"]):r for r in DATA["summary"]}
NAMES={"immediate":"Immediate","fixed":"Fixed 46 kW","rolling":"Rolling","fair":"Rolling + fairness"}
INK=HexColor("#302d36")
SEA=HexColor("#61538d")
MUTE=HexColor("#56515e")
PALE=HexColor("#F5F2F8")
RULE=HexColor("#CCDDE1")
L,RIGHT=44,568
WIDTH=RIGHT-L
c=canvas.Canvas(str(OUT),pagesize=(612,792),pageCompression=1)
c.setTitle("Who Leaves Short? | Smart EV Charging Scheduler")
c.setAuthor("Taiyeba S. Rabab")


def text(x,y,value,size=10,color=INK,bold=False):
    c.setFont("Helvetica-Bold" if bold else "Helvetica",size)
    c.setFillColor(color)
    c.drawString(x,y,str(value))


def box(x,y,w,h,color):
    c.setFillColor(color)
    c.rect(x,y,w,h,fill=1,stroke=0)


def line(y):
    c.setStrokeColor(RULE)
    c.setLineWidth(.7)
    c.line(L,y,RIGHT,y)


def paragraph(y,value,x=L,width=WIDTH,size=10.5,leading=14.8,color=MUTE):
    p=Paragraph(value,ParagraphStyle("copy",fontName="Helvetica",fontSize=size,
                                     leading=leading,textColor=color))
    _,h=p.wrap(width,700)
    p.drawOn(c,x,y-h)
    return y-h


def header(num,title,description):
    text(L,750,"TAIYEBA S. RABAB   /   POWER SYSTEMS PORTFOLIO",8.7,SEA,True)
    text(L,710,title,31,INK,True)
    paragraph(688,description)
    line(650)
    footer(num)


def footer(num):
    line(41)
    text(L,24,"SMART EV CHARGING SCHEDULER   /   ALL RESULTS SIMULATED",8.1,MUTE,True)
    text(552,24,f"{num:02}",8.1,MUTE,True)


def section(y,title):
    text(L,y,title,14,INK,True)


def figure(name,top,max_height=1000):
    path=ROOT/"figures"/f"{name}.png"
    with Image.open(path) as im:
        ratio=im.width/im.height
    w=min(WIDTH,max_height*ratio)
    h=w/ratio
    c.drawImage(str(path),L+(WIDTH-w)/2,top-h,w,h)
    return top-h


def table(top,head,rows,widths,row_h=22):
    assert sum(widths)==WIDTH
    box(L,top-23,WIDTH,23,INK)
    pos=L
    for h,w in zip(head,widths):
        text(pos+8,top-15,h,8.1,white,True)
        pos+=w
    y=top-23
    for i,row in enumerate(rows):
        if i%2==0:
            box(L,y-row_h,WIDTH,row_h,PALE)
        pos=L
        for j,(value,w) in enumerate(zip(row,widths)):
            text(pos+8,y-row_h+7,value,8.8,INK,j==0)
            pos+=w
        y-=row_h
    return y


# 1. Decision and daily charging behavior.
box(0,480,612,312,PALE)
text(L,750,"TAIYEBA S. RABAB   /   POWER SYSTEMS PORTFOLIO",9,SEA,True)
box(L,701,35,4,SEA)
text(L,649,"Who Leaves Short?",46,INK,True)
text(L,606,"Smart EV charging scheduler",24,SEA,True)
a,b,d=[R["warm","nominal",p] for p in ("immediate","rolling","fair")]
paragraph(566,"Twenty EVs request 482 kWh from one apartment transformer. At a 95 °C start with no disruptions, the scheduler updates every 15 minutes to stay below the modeled 100 °C limit and share the energy shortage.",width=490,size=12,leading=17)
vals=[(f'{100*(1-d["peak_load_kW"]/a["peak_load_kW"]):.1f}%',"LOWER PEAK VS IMMEDIATE (kW)"),
      (f'{100*(1-d["unmet_kWh"]/482):.1f}%',"REQUESTED ENERGY DELIVERED"),
      (f'{100*(1-d["worst_kWh"]/b["worst_kWh"]):.1f}%',"SMALLER WORST GAP VS ROLLING")]
for idx,(value,detail) in enumerate(vals):
    x=L+175*idx
    box(x,409,167,60,INK if idx==2 else PALE)
    text(x+9,437,value,24,white if idx==2 else INK,True)
    text(x+9,421,detail,6.6,white if idx==2 else SEA,True)
section(381,"What the schedules changed")
bottom=figure("daily_load_temperature",369,260)
paragraph(bottom-8,"Compared with immediate charging, peak feeder demand fell from <b>186.62 to 138.14 kW</b> and peak modeled temperature fell from 155.27 to 99.996 °C. Adding fairness to rolling control cut the largest deficit from <b>10.15 to 2.56 kWh</b>, but nine drivers missed their targets instead of three.",size=10,leading=13)
footer(1)
c.showPage()

# 2. Reproducible daily schedule and controlled comparison.
header(2,"Same cars, different heat","Matched 24-hour runs share the same arrivals, deadlines, initial battery "
       "energy, apartment demand and weather. The transformer starts at either 60 °C or 95 °C.")
section(625,"Daily schedule for the warm-start fairness policy")
low=figure("driver_schedule",611,max_height=235)
paragraph(low-6,"Each row shows one car's scheduled AC charger power. The included CSV and interactive "
          "dashboard show all 96 intervals and all 20 drivers for every scenario.",size=9.3,leading=12.5)
rows=[]
for policy,label in NAMES.items():
    cool,warm=[R[(start,"nominal",policy)] for start in ("cool","warm")]
    temp=lambda r: f'{r["peak_C"]:.2f}' if r["peak_C"]<99.99 or r["peak_C"]>100 else f'{r["peak_C"]:.3f}'
    rows.append((label,temp(cool),temp(warm),f'{cool["unmet_kWh"]:.2f}',f'{warm["unmet_kWh"]:.2f}',
                 f'{warm["worst_kWh"]:.2f}'))
section(321,"Nominal day results")
end=table(306,["Policy","Cool peak °C","Warm peak °C","Cool unmet","Warm unmet","Warm worst"],
          rows,[113,80,87,80,80,84])
paragraph(end-9,"Unmet and worst values are battery-side kWh at departure. Worst is the largest individual shortfall.",size=9.1,leading=12)
section(149,"A fixed cap ignores heat already in the transformer")
paragraph(136,"The fixed cap delivered the same charging schedule at both starting temperatures. "
          "Its modeled peak rose by <b>7.09 °C</b> on the warm day. The rolling controller accounted for the "
          "warmer start and used less of the early evening's thermal headroom.")
c.showPage()

# 3. What happens to individuals, plus surprise tests.
header(3,"Fairness under pressure","The warm-start comparison tests an energy-first rolling schedule against "
       "a second optimization pass that reduces the largest projected battery-energy deficit.")
bottom=figure("individual_shortfalls",637,170)
paragraph(bottom-7,"On the warm nominal day, total unmet energy stayed near <b>18.03 kWh</b>. The worst "
          "driver shortfall fell from <b>10.15 kWh</b> (EV10) to <b>2.56 kWh</b> (EV01). The shortfall was "
          "spread across nine drivers instead of three.",size=10.3)
section(402,"Warm start by disruption type")
rows=[]
case_labels={"nominal":"Nominal day","early":"Early departures","missing":"Missing meter","combined":"Both disruptions"}
for case,label in case_labels.items():
    a,b=(R[("warm",case,p)] for p in ("rolling","fair"))
    rows.append((label,f'{a["unmet_kWh"]:.2f}',f'{b["unmet_kWh"]:.2f}',f'{a["worst_kWh"]:.2f}',
                 f'{b["worst_kWh"]:.2f}',f'{100*(1-b["worst_kWh"]/a["worst_kWh"]):.1f}%'))
end=table(388,["Scenario","Rolling unmet","Fair unmet","Rolling worst","Fair worst","Reduction"],
          rows,[116,86,79,86,72,85],22)
paragraph(end-9,"Energy values are in kWh. Four drivers left 45 to 90 minutes early. The missing-meter "
          "test masked 11 readings, including one 90-minute block. The controller used a conservative "
          "apartment-demand estimate at each masked slot.",size=10.2)
section(208,"When fairness made the worst shortfall larger")
paragraph(194,"With early departures and missing readings, the 95 °C start produced only a small improvement. At a <b>60 °C start</b> with the same disruptions, the largest deficit <b>rose 21.5%</b>, from 5.21 to 6.34 kWh, even as total unmet energy fell from 12.13 to 11.74 kWh. The controller plans against declared departures. It cannot redistribute energy after a driver disconnects.")
paragraph(102,"Reproduce the reversal in the dashboard. Select Cool and Both disruptions, then compare Rolling with Rolling + fairness. Inspect EV09 in the departure table.",size=9.4)
c.showPage()

# 4. Methods are specific enough to reproduce.
header(4,"What changes under stress?", "In the lower charts, each pair compares rolling control (left) with fairness added (right). Both schedules use the same 20 cars, arrival times and energy requests.")
section(622,"Peak demand and missed energy")
y=figure("fleet_comparison",606,165)
paragraph(y-9,"With a 95 °C start and no disruptions, the fixed cap had the lowest peak demand but reached 107.65 °C. Both rolling policies stayed below 100 °C. They delivered about 464 of the requested 482 kWh.",size=10.3)
section(368,"Largest driver shortfall by scenario")
y=figure("disruption_comparison",350,185)
paragraph(y-10,"Each pair shows the largest individual deficit at departure. A meter gap means missing load readings. Early exit means four cars disconnected ahead of schedule. The last pair combines both disruptions.",size=10.1)
paragraph(104,"<b>EV09, cool start with both disruptions.</b> Fairness lowered the fleet deficit by 0.39 kWh, but EV09 left with 1.12 kWh less energy. A smaller total deficit can hide a worse outcome for one driver.",size=10.1)
c.showPage()
header(5,"Model and verification","Python runs the 15-minute simulation. SciPy HiGHS solves the rolling linear "
       "programs. NumPy handles energy accounting and Matplotlib renders the charts.")
section(622,"Thermal proxy")
y=paragraph(608,"The modeled hot-spot proxy moves toward ambient plus winding-load rise. The 3.1-hour "
            "time constant gives heating under load and cooling when load falls. The load-dependent rise is "
            "55 °C times (feeder kW / 100 kW) squared. All ratings and thermal values are illustrative.")
box(L,y-48,WIDTH,36,PALE)
text(L+10,y-34,"T(next) = a T(now) + (1 - a) [T(ambient) + 55 (P / 100)²],   a = exp(-0.25 / 3.1)",10,INK,True)
section(y-76,"What the controller knows")
y=paragraph(y-90,"Every quarter hour, the optimizer plans for connected vehicles through their declared "
            "deadlines and applies the first interval. It measures modeled transformer temperature and sees "
            "current apartment load when available. Future load uses the issued baseline plus an 8 kW guard. "
            "The same guard replaces missing current readings. Early unplugging is revealed only at disconnection.")
y=paragraph(y-9,"Ten-kW secant segments conservatively approximate the quadratic heating curve in dispatch. "
            "Replay evaluates actual load with the quadratic model. The fairness pass minimizes the worst projected "
            "battery-side deficit while allowing at most 0.25 kWh less planned energy in that solve. "
            "The plan does not know future arrivals.")
section(y-26,"Verification and boundaries")
y=paragraph(y-40,"The run checks per-car charger power, plug availability, target energy conservation and the "
            "temperature ceiling in all rolling strategies. Paired runs use identical exogenous inputs. "
            "The scenario is a single synthetic feeder, with 92% AC-to-battery efficiency and continuously "
            "variable charging. It omits actual transformer nameplate limits, power factor, phase imbalance, "
            "charger quantization and hardware protection.")
paragraph(y-12,"Reproduction commands and all parameters are included in the source ZIP. The simulated "
          "ceiling is a comparison criterion for this study.",size=9.1)
c.showPage()
c.save()
