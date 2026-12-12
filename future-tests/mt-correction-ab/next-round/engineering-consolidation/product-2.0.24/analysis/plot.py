"""Plot the four single-run records using measured node timestamps."""
import numpy as np
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from pathlib import Path
from held_out import BASE, RESULTS, load, mt
fonts = ['C:/Windows/Fonts/msyh.ttc', 'C:/Windows/Fonts/msyhbd.ttc']
for path in fonts:
    if Path(path).is_file():
        font_manager.fontManager.addfont(path)
mpl.rcParams.update({'font.family':['Microsoft YaHei','DejaVu Sans'],'font.size':11,
    'axes.unicode_minus':False, 'axes.edgecolor':'#c3d0de', 'text.color':'#122941',
    'axes.labelcolor':'#34536b','xtick.color':'#44607a','ytick.color':'#44607a'})
fig=plt.figure(figsize=(14.6,8.8),facecolor='white')
grid=fig.add_gridspec(2,6,top=.855,bottom=.14,left=.065,right=.97,wspace=.65,hspace=.69)
axes=[fig.add_subplot(grid[0,i:i+2]) for i in (0,2,4)]+[fig.add_subplot(grid[1,i:i+3]) for i in (0,3)]
for ax,title in zip(axes,['10 rpm 静止起动','60 → 100 rpm 升速','100 → 60 rpm 降速','首段 60 rpm · 末 10 秒','100 rpm · 末 10 秒']):
    ax.set_title(title,loc='left',fontsize=14,fontweight='bold',pad=10)
    ax.spines[['right','top']].set_visible(False)
    ax.grid(axis='y',lw=.7,color='#dce6ee')
    ax.set_axisbelow(True)
for i,(lo,hi,xm,goal) in enumerate([(0,13,1000,10),(55,108,550,100),(55,108,550,60)]):
    ax=axes[i]
    ax.axhline(goal,linestyle='--',lw=1.1,color='#8094a8')
    ax.set(xlim=(-30,xm),ylim=(lo,hi),xlabel='接受目标后时间 (ms)')
    if i==0:ax.set_ylabel('转速幅值 (rpm)')
for ax in axes[3:]:
    ax.axhline(0,linewidth=1,color='#95a9b9')
    ax.set(xlim=(0,360),ylim=(-1.4,1.4),xticks=range(0,361,45),xlabel='MT 单圈角度 (°)')
axes[3].set_ylabel('转速幅值偏差 (rpm)')
for row in RESULTS['captures']:
    tr,t,b,s,m,turn=load(row)
    direction=tr['direction']
    color='#1163bb' if direction==1 else '#d24b2a'
    if tr['profile']=='startup':
        ax=axes[0]
        ax.plot(t/1000,s*direction,color=color,lw=1.7,label='正向' if direction==1 else '反向')
    else:
        for i in (1,2):
            axes[i].plot((t-b[i])/1000,s*direction,color=color,lw=1.8)
        for i in (0,1):
            end=b[i+1]
            mask=(t>=end-1e7)&(t<end)
            angle=turn[mask]%1
            v=s[mask]*direction-abs(tr['platforms'][i]['targetRpm'])
            idx=np.floor(angle*60).astype(int)
            step=np.diff(t[mask])
            weights=np.r_[step,0]+np.r_[0,step]
            counts=np.bincount(idx,weights=weights,minlength=60)
            assert min(counts)>0
            y=np.bincount(idx,weights=weights*v,minlength=60)/counts
            axes[3+i].scatter(np.arange(3,360,6),y,s=12,color=color,alpha=.48,edgecolor='none')
            wave=mt.order_fit(t[mask],angle,v)['order']['8']
            xx=np.linspace(0,360,721)
            fit=wave['real']*np.cos(np.deg2rad(8*xx))-wave['imag']*np.sin(np.deg2rad(8*xx))
            axes[3+i].plot(xx,fit,lw=1.85,color=color)
fig.text(.065,.945,'右轮起动、调速与输出轴角度相关波动',fontsize=22,weight='bold')
fig.text(.065,.905,'Product 2.0.24    /    右轮节点 1    /    2026-12-12    /    四条独立实测记录',fontsize=12,color='#486579')
fig.legend(*axes[0].get_legend_handles_labels(),loc='upper right',bbox_to_anchor=(.975,.967),ncol=2,frameon=False,fontsize=13)
fig.text(.065,.048,'上排使用节点的目标接受时刻。静止起动包含等待 START 的时间。下排圆点为每 6° 内的时间加权平均偏差，曲线为八阶拟合分量。',fontsize=11,color='#486579')
fig.savefig(BASE/'wheel-224.png',dpi=155)
