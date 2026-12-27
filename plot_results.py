"""Generate Matplotlib plots from the EV scheduling results."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
FIG = ROOT/"figures"
DATA = ROOT/"data"
COLORS = {"immediate":"#554E53","fixed":"#C97830","rolling":"#56B4E9","fair":"#805D9F"}
NAMES = {"immediate":"Immediate","fixed":"Fixed 46 kW","rolling":"Rolling","fair":"Rolling + fairness"}
INK = "#302d36"

plt.rcParams.update({
    "font.family":"DejaVu Sans","font.size":10,"text.color":INK,"axes.labelcolor":INK,
    "axes.titlecolor":INK,"axes.spines.top":False,"axes.spines.right":False,
    "axes.edgecolor":"#a6bac3","grid.color":"#d8e5e9","grid.linewidth":.75
})


def read(name):
    with (DATA/name).open(newline="") as file:
        return list(csv.DictReader(file))


def times(ax, maximum=24, step=4):
    at = np.arange(0,maximum+1,step)
    ax.set(xlim=(0,maximum),xticks=at,
           xticklabels=[f"{(16+int(t))%24:02}:00" for t in at])


def save(fig,name):
    fig.savefig(FIG/f"{name}.png",dpi=205,bbox_inches="tight",pad_inches=.10)
    fig.savefig(FIG/f"{name}.svg",bbox_inches="tight",pad_inches=.10,metadata={"Date":None})
    plt.close(fig)


def dispatch_overview(rows):
    fig,(power,temp)=plt.subplots(2,1,figsize=(9.5,4.8),sharex=True,layout="constrained")
    for policy,color in COLORS.items():
        group = [r for r in rows if r["start"]=="warm" and r["case"]=="nominal" and r["policy"]==policy]
        x = .25*np.arange(97)
        apartment = np.array([float(r["apartment_kW"]) for r in group])
        load = np.array([float(r["meter_total_kW"]) for r in group])
        states = np.r_[float(group[0]["start_C"]),[float(r["end_C"]) for r in group]]
        power.step(x,np.r_[load,load[-1]],where="post",color=color,label=NAMES[policy],linewidth=3.0 if policy=="rolling" else 1.75,linestyle={"fair":"--","immediate":"-","fixed":"-.","rolling":"-"}[policy])
        temp.plot(x,states,color=color,linewidth=2.9 if policy=="rolling" else 1.7,linestyle={"fair":"--","immediate":"-","fixed":"-.","rolling":"-"}[policy])
    power.step(x,np.r_[apartment,apartment[-1]],where="post",color="#4a464d",alpha=.55,linewidth=1,
               linestyle=":",label="Apartment only")
    temp.axhline(100,color="#202a30",alpha=.75,linewidth=1,linestyle="--")
    temp.text(16.2,108,"100 °C study ceiling",color="#4d5359",fontsize=8)
    power.set(ylabel="Feeder load (kW)",title="Warm start, nominal inputs")
    temp.set(ylabel="Thermal proxy (°C)",xlabel="Clock time from 16:00 (next day after midnight)")
    power.legend(loc="upper right",ncol=2,fontsize=8,frameon=False)
    for ax in (power,temp):
        ax.grid(False)
        ax.set_axisbelow(True)
    times(temp)
    save(fig,"daily_load_temperature")


def timetable(rows):
    fig,ax=plt.subplots(figsize=(9.5,4.2),layout="constrained")
    group=[r for r in rows if r["start"]=="warm" and r["case"]=="nominal" and r["policy"]=="fair"]
    names=[f"EV{i:02}" for i in range(1,21)]
    values=np.array([[float(r[name]) for r in group] for name in names])
    heat=ax.imshow(values,origin="upper",extent=(0,24,20.5,.5),aspect="auto",
                   interpolation="none",cmap=matplotlib.colors.LinearSegmentedColormap.from_list("sky",["#fbfbfc","#d7f1fe","#92d6f7","#3999CC"]),vmin=0,vmax=11)
    bar=fig.colorbar(heat,ax=ax,pad=.018,shrink=.95)
    bar.set_label("Charger AC power (kW)")
    bar.set_ticks([0,3,6,9,11])
    ax.set(yticks=np.arange(1,21),yticklabels=names,
           xlabel="Clock time from 16:00 (next day after midnight)")
    ax.tick_params(axis="y",labelsize=8)
    times(ax)
    save(fig,"driver_schedule")


def fairness_chart(rows):
    fig,ax=plt.subplots(figsize=(9.5,2.9),layout="constrained")
    names=[f"EV{i:02}" for i in range(1,21)]
    for j,policy in enumerate(("rolling","fair")):
        group=[r for r in rows if r["start"]=="warm" and r["case"]=="nominal" and r["policy"]==policy]
        values=[float(r["unmet_kWh"]) for r in group]
        assert [r["driver"] for r in group]==names
        ax.bar(np.arange(len(names))+(-.18 if j==0 else .18),values,
               .34,color=COLORS[policy],label=NAMES[policy])
    ax.legend(loc="upper right",frameon=False,ncols=2,fontsize=8.5)
    ax.set(xticks=np.arange(len(names)),xticklabels=names,ylim=(0,11.7),ylabel="Shortfall (kWh)")
    ax.tick_params(axis="x",labelrotation=45,labelsize=8)
    ax.grid(False)
    ax.set_axisbelow(True)
    save(fig,"individual_shortfalls")


def compare(rows):
    lookup={(r['start'],r['case'],r['policy']):r for r in rows}
    def value(start,case,policy,key):
        return float(lookup[start,case,policy][key])
    fig,axes=plt.subplots(1,2,figsize=(9.5,2.9),layout="constrained")
    for ax,metric,title,limit in zip(axes,['peak_load_kW','unmet_kWh'],['Peak feeder demand (kW)','Fleet shortfall (kWh)'],[230,24]):
        vals=[value('warm','nominal',p,metric) for p in COLORS]
        ax.barh(range(4),vals,color=['#736E72','#DC9555',COLORS['rolling'],COLORS['fair']],height=.54)
        ax.set(yticks=range(4),yticklabels=['Immediate','Fixed cap','Rolling','Fairness'],xlim=(0,limit))
        ax.invert_yaxis()
        ax.set_title(title,loc='left',fontsize=12,fontweight='bold')
        for j,v in enumerate(vals):
            ax.text(v+limit*.018,j,f'{v:.2f}',va='center',fontsize=10)
        ax.set_axisbelow(True)
        ax.grid(False)
    save(fig,'fleet_comparison')
    fig,axes=plt.subplots(1,2,figsize=(9.5,3.25),layout="constrained",sharey=True)
    for ax,start in zip(axes,['warm','cool']):
        for j,p in enumerate(['rolling','fair']):
            v=[value(start,c,p,'worst_kWh') for c in ['nominal','missing','early','combined']]
            bars=ax.bar(np.arange(4)+(.19 if j else -.19),v,.36,color=COLORS[p],label=NAMES[p])
            ax.bar_label(bars,fmt='%.2f',padding=3,fontsize=8.5)
        ax.set(xticks=range(4),xticklabels=['Normal','Meter gap','Early exit','Both'],ylim=(0,15))
        ax.set_title('95 °C start' if start=='warm' else '60 °C start',loc='left',fontweight='bold')
        ax.tick_params(axis='x',labelsize=9)
        ax.grid(False)
        ax.set_axisbelow(True)
    axes[0].set_ylabel('Largest shortfall (kWh)')
    axes[1].legend(frameon=False,loc='upper center',ncol=2,fontsize=9)
    save(fig,'disruption_comparison')


if __name__=="__main__":
    FIG.mkdir(exist_ok=True)
    schedule=read("quarter_hour_schedules.csv")
    dispatch_overview(schedule)
    timetable(schedule)
    fairness_chart(read("driver_outcomes.csv"))

    compare(read("scenario_summary.csv"))
