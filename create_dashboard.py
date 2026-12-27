"""Export a self-contained interactive schedule viewer."""
import csv
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"
PAGE="""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Smart EV Charging Scheduler</title>
<style>
:root{font-family:system-ui,sans-serif;color:#302d36;background:#f3f5fb;color-scheme:light}
*{box-sizing:border-box}main{max-width:1100px;margin:auto;padding:30px 18px}h1{font-size:clamp(2rem,6vw,3.4rem);margin:.18em 0}.tag{font-weight:750;letter-spacing:.09em;color:#665290;font-size:.79rem}h2{font-size:1.16rem;margin:0 0 .7em}
p{line-height:1.48;margin:.5em 0 1em}.panel{border:1px solid #d4e3e4;border-radius:13px;background:#fff;padding:18px;margin:15px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(124px,1fr));gap:13px}label,small{display:block;color:#56515e;font-size:.83rem;font-weight:640}
select,input{width:100%;font:inherit}select{padding:8px;border:1px solid #a7bec2;border-radius:6px;background:#fafaff;color:#302d36;margin-top:4px}
strong{display:block;font-size:1.2rem;margin-bottom:.25em}.metrics{margin-top:18px;padding-top:13px;border-top:1px solid #d4e3e4}
svg{width:100%;height:auto;font:13px system-ui,sans-serif;display:block}.scroll{overflow-x:auto}.scroll svg{min-width:590px}.heat p{font-size:.88rem}
table{width:100%;min-width:600px;border-collapse:collapse;font-size:.88rem;text-align:left}th,td{padding:.55em .5em;border-bottom:1px solid #dce8e9}thead{background:#ededfa}tr.alert td:last-child{color:#894018;font-weight:700}
input[type=range]{accent-color:#675091;display:block;margin:8px 0}
</style>
<main>
<div class="tag">POWER SYSTEMS PORTFOLIO / SIMULATED DATA</div>
<h1>Smart EV charging scheduler</h1>
<p>Explore the 15-minute dispatch, transformer temperature and individual battery energy for 20 cars.</p>
<section class="panel">
<div class="grid">
<label>Transformer start<select id="start"><option value="warm">Warm · 95 °C</option><option value="cool">Cool · 60 °C</option></select></label>
<label>Scenario<select id="case"><option value="nominal">Nominal</option><option value="early">Early departures</option><option value="missing">Missing meter</option><option value="combined">Both disruptions</option></select></label>
<label>Dispatch<select id="policy"><option value="fair">Rolling + fairness</option><option value="rolling">Rolling</option><option value="fixed">Fixed 46 kW cap</option><option value="immediate">Immediate</option></select></label>
</div>
<p id="compare" aria-live="polite"></p><div class="grid metrics">
<div><strong id="peak"></strong><small>Peak transformer proxy</small></div>
<div><strong id="total"></strong><small>Fleet energy missed</small></div>
<div><strong id="worst"></strong><small>Worst individual miss</small></div>
<div><strong id="count"></strong><small>Drivers below target</small></div>
</div>
</section>
<section class="panel">
<h2>Feeder load and transformer temperature</h2>
<label for="slot">Inspect a quarter hour</label><input id="slot" type="range" min="0" max="95" value="0">
<p id="snapshot" aria-live="polite"></p>
<div class="scroll"><svg id="line" viewBox="0 0 1000 286" role="img" aria-label="Feeder load and modeled transformer temperature versus time"></svg></div>
</section>
<section class="panel heat">
<h2>Charging schedule by driver</h2>
<p>Deeper sky blue indicates higher AC charging power. Hover over an interval for the exact kW.</p>
<div class="scroll"><svg id="heat" viewBox="0 0 1000 361" role="img" aria-label="Individual driver charging heatmap"></svg></div>
</section>
<section class="panel">
<h2>Individual departure outcomes</h2>
<div class="scroll"><table>
<thead><tr><th>Driver</th><th>Arrival</th><th>Declared departure</th><th>Actual departure</th><th>Target added</th><th>Delivered</th><th>Shortfall</th></tr></thead>
<tbody id="drivers"></tbody>
</table></div>
</section>
</main>
<script id="payload" type="application/json">__DATA__</script>
<script>
const byId = id => document.getElementById(id);
const data = JSON.parse(byId("payload").textContent);
const num = (n,d=2) => Number(n).toFixed(d);
const ids = Array.from({length:20},(_,j) => "EV"+String(j+1).padStart(2,"0"));
const key = () => ["start","case","policy"].map(id => byId(id).value).join("-");
const part = () => data[key()];
const left = 57, width = 922;
const x = slot => left + width*slot/96;
function tickLabels(y) {
  return [0,16,32,48,64,80,96].map(i => {
    const hour = String((16+i/4)%24).padStart(2,"0");
    return '<text x="'+x(i)+'" y="'+y+'" text-anchor="middle" fill="#56515e">'+hour+':00</text>';
  }).join("");
}
function renderLine() {
  const index = Number(byId("slot").value);
  const run = part(), row = run.slots[index];
  byId("snapshot").textContent = row[0] + " · apartment " + num(row[1],1) + " kW"
    + " · EVs " + num(row[2],1) + " kW · interval-end " + num(row[4],1) + " °C"
    + (row[5] ? "" : " · apartment meter unavailable");
  const panels = [
    {title:"Total feeder load (kW)",from:20,to:250,top:24,bottom:126,ticks:[50,100,150,200,250],color:"#675091",
     series:run.slots.map(r=>r[1]+r[2]),isStep:true},
    {title:"Transformer proxy (°C)",from:25,to:165,top:162,bottom:257,ticks:[50,100,150],color:"#56B4E9",
     series:[run.summary.initial_C,...run.slots.map(r=>r[4])],isStep:false}
  ];
  const markup = [];
  for (const panel of panels) {
    const y = v => panel.bottom - (panel.bottom-panel.top)*(v-panel.from)/(panel.to-panel.from);
    markup.push('<text x="'+left+'" y="'+(panel.top-10)+'" fill="#302d36">'+panel.title+'</text>');
    for (const value of panel.ticks) {
      const highlight = !panel.isStep && value === 100;
      markup.push('<path d="M'+left+','+y(value)+' H'+x(96)+'" stroke="'+(highlight ? "#9b6450" : "#d8e5e9")+'"'+(highlight ? ' stroke-dasharray="4 3"' : "")+'/>');
      markup.push('<text x="48" y="'+(y(value)+4)+'" fill="#56515e" text-anchor="end">'+value+'</text>');
    }
    const points = [];
    panel.series.forEach((v, i) => {
      points.push(x(i)+","+y(v));
      if (panel.isStep) points.push(x(i+1)+","+y(v));
    });
    markup.push('<polyline fill="none" stroke="'+panel.color+'" stroke-width="2.5" points="'+points.join(" ")+'"/>');
    markup.push('<path d="M'+x(index)+','+panel.top+' V'+panel.bottom+'" stroke="#38343c" stroke-dasharray="3 3"/>');
  }
  byId("line").innerHTML = markup.join("")+tickLabels(279);
}
function renderAll() {
  const run = part(), m=run.summary;
  const ref = byId("policy").value==="fair" ? "rolling":"immediate";
  const base = data[[byId("start").value,byId("case").value,ref].join("-")].summary;
  const change = (a,b) => Math.abs(b-a)<0.00001 ? "unchanged" : a<0.00001 ? "up "+num(b-a)+" kWh" : (b>a?"up ":"down ")+num(100*Math.abs(b-a)/a,1)+"%";
  byId("compare").textContent=ref===byId("policy").value ? "Immediate charging is the baseline for this scenario." :
    "Compared with "+ref+" charging, peak feeder demand is "+change(base.peak_load_kW,m.peak_load_kW)+
    " and the largest individual shortfall is "+change(base.worst_kWh,m.worst_kWh)+
    ". Drivers below target, baseline vs selected: "+base.short_drivers+" vs "+m.short_drivers+".";
  byId("peak").textContent = num(m.peak_C,3) + " °C";
  byId("total").textContent = num(m.unmet_kWh) + " kWh";
  byId("worst").textContent = m.worst_driver ? m.worst_driver+" · "+num(m.worst_kWh)+" kWh" : "0.00 kWh";
  byId("count").textContent = m.short_drivers+" / 20";
  byId("drivers").innerHTML = run.drivers.map(r =>
    '<tr'+(r[6]>0.0001?' class="alert"':"")+'><td>'+r[0]+'</td><td>'+r[1]+'</td><td>'+r[2]+'</td><td>'+r[3]
    +'</td><td>'+num(r[4])+' kWh</td><td>'+num(r[5])+' kWh</td><td>'+num(r[6])+' kWh</td></tr>').join("");
  const palette = ["#f7f9fb","#dcf2fd","#c2e8f9","#a4d9f3","#83c8eb","#62b9e4","#419aca"];
  let markup = "";
  for (let j=0;j<20;j++) {
    const top=11+j*16;
    markup += '<text x="49" y="'+(top+11)+'" text-anchor="end" fill="#56515e">'+ids[j]+'</text>';
    for (let i=0;i<96;i++) {
      const row=run.slots[i], value=row[6+j], fill=palette[Math.min(6,Math.ceil(6*value/11))];
      markup += '<rect x="'+x(i)+'" y="'+top+'" width="'+(width/96-.35)+'" height="14" fill="'+fill
        +'"><title>'+ids[j]+' · '+row[0]+' · '+num(value)+' kW</title></rect>';
    }
  }
  byId("heat").innerHTML = markup+tickLabels(351);
  renderLine();
}
["start","case","policy"].forEach(id => byId(id).addEventListener("change",renderAll));
byId("slot").addEventListener("input",renderLine);
renderAll();
</script>
</html>
"""


def generate():
    result={}
    for r in json.loads((DATA/"results.json").read_text())["summary"]:
        key="-".join(r[k] for k in ("start","case","policy"))
        result[key]={"summary":r,"slots":[],"drivers":[]}
    vehicles=[f"EV{i:02}" for i in range(1,21)]
    with (DATA/"quarter_hour_schedules.csv").open(newline="") as file:
        for row in csv.DictReader(file):
            key="-".join(row[k] for k in ("start","case","policy"))
            result[key]["slots"].append([
                row["time"], *[round(float(row[k]),5) for k in ("apartment_kW","ev_total_kW","start_C","end_C")],
                int(row["meter_observed"]), *[round(float(row[k]),5) for k in vehicles],
            ])
    with (DATA/"driver_outcomes.csv").open(newline="") as file:
        for row in csv.DictReader(file):
            key="-".join(row[k] for k in ("start","case","policy"))
            result[key]["drivers"].append([
                *[row[k] for k in ("driver","arrival","declared_departure","actual_departure")],
                *[round(float(row[k]),5) for k in ("requested_kWh","delivered_kWh","unmet_kWh")],
            ])
    assert len(result)==32 and all(len(v["slots"])==96 and len(v["drivers"])==20 for v in result.values())
    (ROOT/"EV_Charging_Dashboard.html").write_text(PAGE.replace("__DATA__",json.dumps(result,separators=(",",":"))))


if __name__=="__main__":
    generate()
