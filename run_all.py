"""Python 3.11
python run_all.py          -> Paper.xlsx
python run_all.py --extra  -> Additional.xlsx
python -m pip install numpy==2.3.3 pandas==2.3.2 scipy==1.17.1 statsmodels==0.14.5 XlsxWriter==3.2.9 openpyxl==3.1.5 patsy==1.0.3
"""
import argparse
from pathlib import Path
import html
import re
import os

for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS'):
    os.environ[key]='1'

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Reproduce the manuscript and appendix in Paper.xlsx.")
    parser.add_argument('--extra', action='store_true', help="Run optional analyses only (Additional.xlsx).")
    args = parser.parse_args()

try:
    import numpy as np
    import pandas as pd
    import statsmodels.api as sm
    import statsmodels.formula.api as smf
    from scipy.stats import ttest_ind, t
    from statsmodels.stats.multitest import multipletests
    import openpyxl
    import xlsxwriter
except ModuleNotFoundError as exc:
    raise SystemExit(f"Missing {exc.name}. Install dependencies with:\npython -m pip install numpy==2.3.3 pandas==2.3.2 scipy==1.17.1 statsmodels==0.14.5 XlsxWriter==3.2.9 openpyxl==3.1.5 patsy==1.0.3") from None

ROOT = Path(__file__).resolve().parent
BOOK = ROOT / 'Bandit_Producer_Data_Book.xlsx'
ONE='1b_10s_10r_1usd'
TWO='2b_10s_10r_1usd'
THREE='3b_10s_1r_1usd'
CHOICE='2b_10s_10r_alloc_1usd'
RED='2b_10s_10r_taxred_1usd'
BOTH='2b_10s_10r_alloc_taxred_1usd'
ORDER=['1b_100s_1r_1usd','1b_50s_1r_1usd','1b_50s_5r_5usd',ONE,'1b_10s_10r_4usd',
       '2b_50s_1r_1usd',TWO,CHOICE,RED,BOTH,THREE]

def load_data():
    source = BOOK
    if not source.is_file():
        copies = [x for x in ROOT.glob(BOOK.stem+'*.xlsx') if re.fullmatch(r' ?\(\d+\)',x.stem[len(BOOK.stem):])]
        if len(copies) != 1:
            raise SystemExit(f"Place {BOOK.name} next to the script.")
        source = copies[0]
    with pd.ExcelFile(source) as book:
        p,d=[book.parse(name,dtype=dict.fromkeys(['participant_id','group_id','group_id_hash'],str),
            keep_default_na=False,na_values=['']) for name in ['Participant rounds','Group rounds']]
    p=p.sort_values(['treatment_id','group_id','round','role']).reset_index(drop=True)
    d=d.sort_values(['treatment_id',G,'round']).reset_index(drop=True)
    for col in p.filter(regex='^round__(if_you_assigned|dynamic_label)'):
        by=p.groupby('participant_id')[col]
        p[col]=p[col].fillna(by.transform('first').where(by.transform('nunique').eq(1)))
    pm,dm=sample_masks(p,True),sample_masks(d)
    require(set(p.treatment_id)==set(d.treatment_id)==set(ORDER),'Treatment mismatch')
    validate(p,d,pm,dm)
    return p,d,pm,dm

def reproduce_paper():
    p,d,pm,dm=load_data()
    print('Reproducing manuscript and appendix...',flush=True)
    results=dict(tables(p,d,pm,dm))
    require(np.isfinite(results['Table 3']['Estimate']).all(),'Non-finite primary estimate')
    require(len(results['Table 4 contrasts'].query("Sample=='Primary'"))==30,'Missing comparison')
    points=results['Fig 5']
    require(np.allclose(points[['Producer pay','Bandits total','Cost','Unsolved']].sum(axis=1),10),'Figure 5 accounting mismatch')
    require(np.allclose(results['Fig B3'].iloc[:,1:].sum(),100),'Invalid effort bins')
    export(results)
    print('Paper.xlsx')


def require(condition, message):
    if not bool(condition):
        raise ValueError(message)

def validate(p,d,pm,dm):
    require(len(p)==8977 and len(d)==3839 and p.participant_id.nunique()==1193
            and d[G].nunique()==502,'Unexpected release coverage')
    require(not p.duplicated(['participant_id','round']).any(),'Duplicate participant-round')
    require(p.groupby('participant_id').group_id.nunique().eq(1).all(),'Participant changed groups')
    require(p.is_bot.isin([0,1]).all(),'Invalid timeout indicator')
    for key in pm:
        a=p[pm[key]].groupby(['treatment_id','round']).group_id.nunique()
        b=d[dm[key]].groupby(['treatment_id','round'])[G].nunique()
        require(a.equals(b),'Sample counts disagree: '+key)
    def same(x,y,msg):
        require(np.allclose(x,y,equal_nan=True),msg)
    same(d.producer_effort_share,d.producer_sliders_correct/d.n_sliders,'Invalid effort share')
    same(d.claim_sum_raw_pct,d[['tax_A_pct','tax_B_pct','tax_C_pct']].sum(axis=1).where(d.claims_complete.eq(1)),'Claim sum mismatch')
    chosen=d.claim_sum_raw_pct.copy()
    for who in ['A','B']:
        use=d.allocation_choice.eq(who) & chosen.notna()
        chosen.loc[use]=d.loc[use,'tax_'+who+'_pct']
    same(chosen,d.applicable_tax_raw_pct,'Recipient mismatch')
    same(chosen.clip(upper=100),d.applicable_tax_capped_pct,'Incorrect pre-reduction cap')
    same((d.protection_pct*d.producer_sliders_solved_recorded/100).round(),d.protection_cost_points,'Resistance cost mismatch')
    same((chosen-10*d.protection_cost_points.fillna(0)).clip(0,100),d.effective_tax_pct,'Incorrect effective rate')
    z=d[d.complete_group==1]
    same(z.producer_payoff_points+z.bandit_payoff_total_points,z.group_payoff_points,'Transfer mismatch')
    require(p.groupby('participant_id').round__payoff.sum().ge(0).all(),'Negative game total')
    for role,field in [('Producer','producer_payoff_points'),('Bandit','bandit_payoff_total_points')]:
        a=p[pm['complete'] & p.role.str.startswith(role)].groupby(['treatment_id','round']).round__payoff.sum()
        b=z.groupby(['treatment_id','round'])[field].sum()
        same(a,b,'Sheet totals disagree for '+role)

def sample_masks(x, participant=False):

    keys = ['treatment_id', 'group_id' if participant else 'group_id_hash']
    require(x[keys+['round']].notna().all().all(), 'Missing group/round key')
    require(not x.duplicated(keys+['round']+(['participant_id'] if participant else [])).any(), 'Duplicate row key')
    g=x.groupby(keys, dropna=False)
    if participant:
        expected=x.number_of_bandits+1
        observed_roles=x.groupby(keys+['round']).role.transform(lambda s: len(s)==s.nunique())
        valid_role=x.role.eq('Producer') | pd.concat([x.role.eq('Bandit '+letter) & x.number_of_bandits.ge(i) for i,letter in enumerate('ABC',1)],axis=1).any(axis=1)
        valid_round=x['round'].between(1,x.number_of_rounds)
        complete=(g['round'].transform('nunique').eq(x.number_of_rounds)
                  & g.role.transform('nunique').eq(expected)
                  & g.role.transform('size').eq(expected*x.number_of_rounds)
                  & (observed_roles & valid_role & valid_round).groupby([x[k] for k in keys]).transform('all'))
        flags=x.is_bot.isin([0,1])
        clean=complete & (flags & x.is_bot.eq(0)).groupby([x[k] for k in keys]).transform('all')
        correct=complete & g.control_initial_status.transform(lambda s:s.eq('all_recorded_initial_checks_correct').all())
        round_clean=(flags & x.is_bot.eq(0)).groupby([x[k] for k in keys+['round']]).transform('all')
    else:
        complete=(g.complete_group.transform(lambda s:s.eq(1).all())
                  & g['round'].transform('nunique').eq(x.n_rounds_design)
                  & x['round'].between(1,x.n_rounds_design).groupby([x[k] for k in keys]).transform('all'))
        clean=complete & g.complete_human_group.transform(lambda s:s.eq(1).all())
        correct=complete & g.all_players_control_initial_correct.transform(lambda s:s.eq(1).all())
        round_clean=x.complete_human_group.eq(1)
    return dict(primary=x['round'].notna(),complete=complete,rounds=complete & round_clean,
                clean=clean,correct=correct,both=clean & correct)

def eligible(g):
    cells = ['1b_10s_10r_1usd', '2b_10s_10r_1usd']
    base = g.loc[g.treatment_id.isin(cells) & g.producer_human.eq(1)
                 & g.all_claims_human.eq(1) & g.producer_effort_share.notna()
                 & g.applicable_tax_capped_pct.notna()].copy()
    base['gid'] = base.treatment_id.astype(str) + '/' + base.group_id_hash.astype(str)
    base['rate'] = base.applicable_tax_capped_pct / 10
    base['share'] = base.producer_effort_share * 100
    base['active'] = base.producer_participated.astype(float) * 100
    base['two'] = base.n_bandits - 1
    base['cap'] = base.rate.eq(10).astype(int)
    if (base.duplicated(['gid','round']).any() or not base.share.between(0,100).all()
        or not base.rate.between(0,10).all() or not base.active.isin([0,100]).all()
        or not base.active.eq(100).eq(base.share.gt(0)).all()
        or not np.allclose(base.rate * 10, base.effective_tax_pct)
        or not np.allclose(base.share / 10, base.producer_sliders_solved_recorded)):
        raise ValueError('Inconsistent H2 rate, participation, effort or group-round key')
    return base

def weights(d):

    return 1 / d.groupby('gid')['round'].transform('size')

def linear(d, outcome, separate_rounds=False, contrast=False):
    y = 'active' if outcome == 'Participation' else 'share'
    formula = y + ' ~ rate + C(gid) + C(round)'
    term = 'rate'
    if separate_rounds:

        d = d.copy()
        for r in sorted(d['round'].unique())[1:]:
            col = 'two_round_' + str(int(r))
            d[col] = d.two * d['round'].eq(r)
            formula += ' + ' + col
    if contrast:
        term = 'rate:two'
        formula += ' + ' + term
    w = weights(d)
    fit = smf.wls(formula, d, weights=w, missing='raise').fit(
        cov_type='cluster', cov_kwds={'groups':d.gid}, use_t=True)
    if fit.model.rank != len(fit.params) or not np.isfinite(fit.bse[term]):
        raise ValueError('H2 model not identified: ' + formula)
    lo, hi = fit.conf_int().loc[term]
    groups = d.gid.nunique()
    return dict(groups=groups, estimate_pp=fit.params[term], se=fit.bse[term],
                low=lo, high=hi, p=fit.pvalues[term], term=term,
                status='descriptive only' if groups < 10 else 'estimated',
                formula=formula)

def resample(x,rng):
    return rng.choice(x,size=(9999,len(x)),replace=True).mean(axis=1)

def interval(x,seed):
    return np.quantile(resample(x,np.random.default_rng(seed)),[.025,.975])

def by_group(z,col):
    return z.groupby('group_id_hash',sort=True)[col].mean().dropna().to_numpy(float)

def baselines(d):

    trio=[ONE,TWO,THREE]
    z=d[d.treatment_id.isin(trio)].copy()
    z['effort']=100*z.producer_effort_share.where(z.producer_human.eq(1))
    z['participation']=100*z.producer_participated.where(z.producer_human.eq(1))
    z['claims']=z.claim_sum_human_pct.where(z.all_claims_human.eq(1))
    z['individual']=z.claims/z.n_bandits
    z['producer']=z.producer_payoff_human_points.where(z.producer_human.eq(1))
    z['bandits']=z.bandit_payoff_total_points.where(z.complete_human_group.eq(1))
    z['earnings']=z.group_payoff_points.where(z.complete_human_group.eq(1))
    first=[]; paths=[]; gaps=[]
    for i,col in enumerate(['effort','participation','individual','claims','producer','bandits','earnings']):
        for j,cell in enumerate(trio):
            x=by_group(z[(z.treatment_id==cell)&(z['round']==1)],col)
            first.append([col,cell,len(x),x.mean(),*interval(x,20261280+i*10+j)])
    def compare(col,rnd,a,b,seed):
        rng=np.random.default_rng(seed)
        da=resample(a,rng);db=resample(b,rng)
        gaps.append([col,rnd,a.mean(),b.mean(),b.mean()-a.mean(),*np.quantile(db-da,[.025,.975]),len(a),len(b),seed])
    for i,col in enumerate(['effort','claims','earnings']):
        for r in range(1,11):
            values=[]
            for j,cell in enumerate(trio[:2]):
                x=by_group(z[(z.treatment_id==cell)&(z['round']==r)],col)
                values.append(x)
                paths.append([col,r,cell,len(x),x.mean(),*interval(x,20261212+i*100+r*2+j)])
            if r in (1,10): compare(col,r,*values,20261212+1000+i*100+r)
    z['all_bandits']=z.bandit_payoff_total_points.where(z.complete_group.eq(1))
    a,b=[by_group(z[z.treatment_id==c],'all_bandits') for c in trio[:2]]
    compare('all_bandits','All',a,b,20263212)
    return {'First round':pd.DataFrame(first,columns=['Outcome','Cell','Groups','Mean','Low','High']),
            'Baseline gaps':pd.DataFrame(gaps,columns=['Outcome','Round','One','Two','Two minus one','Low','High','Groups 1B','Groups 2B','Seed']),
            'Fig B2 Trajectories':pd.DataFrame(paths,columns=['Outcome','Round','Cell','Groups','Mean','Low','High'])}

def unit_value(a):

    v=a[a.complete_human_group.eq(1)&a.producer_sliders_solved_recorded.gt(0)]
    gross=v.group_payoff_points+v.protection_cost_points.fillna(0)
    unit=gross/v.producer_sliders_solved_recorded
    if not len(unit) or not np.isfinite(unit).all() or unit.min()<=0 or not np.allclose(unit,unit.iloc[0]):
        raise ValueError('Check points per slider in '+str(a.treatment_id.iloc[0]))
    return float(unit.iloc[0])

def profiles(d):

    summary=[];limits=[]
    for cell in ORDER:
        a=d[d.treatment_id==cell].copy()
        valid=a.producer_human.eq(1)
        claims=a.all_claims_human.eq(1)
        full=a.complete_group.eq(1)
        per_slider=unit_value(a)
        scale=10/(a.n_sliders*per_slider)
        a['effort']=10*a.producer_effort_share.where(valid)
        a['zero']=100*a.effort.eq(0).where(valid).astype(float)
        a['full']=100*a.effort.eq(10).where(valid).astype(float)
        a['own']=a.claim_sum_human_pct.where(claims)/a.n_bandits
        a['combined']=a.claim_sum_human_pct.where(claims)
        a['producer']=scale*a.producer_payoff_human_points.where(valid)
        a['each']=scale*a.bandit_payoff_mean_points.where(full)
        a['total']=scale*a.bandit_payoff_total_points.where(full)
        a['earnings']=scale*a.group_payoff_points.where(full)
        a['cost']=scale*a.protection_cost_points.where(full)
        h=a[a.complete_human_group.eq(1)]
        summary.append([cell,h.group_id_hash.nunique(),*[by_group(h,c).mean() if h[c].notna().any() else np.nan for c in
                         ['effort','zero','full','producer','cost','own','combined','each','total','earnings']]])
    for c in [RED,BOTH]:
        t=d[d.treatment_id.eq(c)&d.complete_human_group.eq(1)&d.applicable_tax_capped_pct.eq(100)]
        below=t.effective_tax_pct.lt(100);positive=t.producer_payoff_points.gt(0)
        limits.append([c,len(t),t.group_id_hash.nunique(),below.sum(),positive.sum(),(below&positive).sum()])
    tab=pd.DataFrame(summary,columns=['Cell','Groups','Effort','Zero (%)','Full (%)','Producer pay','Cost','Own rate','Claim sum','Each Bandit','Bandits total','Group pay'])
    tab['Points per slider']=[unit_value(d[d.treatment_id.eq(c)]) for c in ORDER]
    if not np.allclose(tab.Effort,tab['Group pay']+tab.Cost.fillna(0)):
        raise ValueError('Table 2 accounting identity failed')
    return {'Table 2':tab,
            'B2 Rate reduction':pd.DataFrame(limits,columns=['Cell','Rounds at cap','Groups','Below cap','Positive payoff','Both'])}

def exclusion_check(d,dm):

    rows=[]
    for sample,mask in dm.items():
        z=d[mask].copy()
        z=z[z.complete_human_group.eq(1)&z.treatment_id.str.contains('alloc')&z.allocation_choice.isin(['A','B','default'])].sort_values(['group_id_hash','round'])
        v=z.merge(z.assign(round=z['round']-1),on=['group_id_hash','round'],suffixes=('','_next'))
        q=pd.concat([v.assign(who=v.group_id_hash+c,x=v['tax_'+c+'_pct'],y=v['tax_'+ot+'_pct'],excluded=(~v.allocation_choice.isin([c,'default'])).astype(int),lower=(v['tax_'+c+'_pct_next']<v['tax_'+c+'_pct']).astype(int)) for c,ot in [('A','B'),('B','A')]],ignore_index=True)
        q['higher']=(q.x>q.y).astype(int)

        for label,a in [('All eligible',q),('Positive current output',q[q.producer_effort_share>0])]:
            g=a.group_id_hash.nunique()
            row=[sample,label,len(a),g]
            if g<10 or a.excluded.nunique()<2:
                rows.append(row+[None]*4+['Insufficient support'])
                continue
            model=smf.wls('lower~excluded+x+y+I(x**2)+I(y**2)+higher+C(who)+C(round)',data=a,
                          weights=1/a.groupby('group_id_hash')['round'].transform('size'))
            if np.linalg.matrix_rank(model.exog)!=model.exog.shape[1]:
                rows.append(row+[None]*4+['Rank deficient'])
                continue
            r=model.fit(cov_type='cluster',cov_kwds={'groups':a.group_id_hash},use_t=True)
            rows.append(row+[100*r.params.excluded,*(100*r.conf_int().loc['excluded'].values),r.pvalues.excluded,'Estimated'])
    return pd.DataFrame(rows,columns=['Sample','Current round','Transitions','Groups','Difference (pp)','Low 95%','High 95%','p','Status'])

def curves(d):
    z=d[d.treatment_id.eq(ONE)&d.complete_human_group.eq(1)].copy()
    z['x']=z.effective_tax_pct/100
    z['revenue']=z.bandit_payoff_total_points
    z['output']=z.producer_sliders_solved_recorded
    grid=np.linspace(z.x.min(),z.x.max(),250)
    df=pd.DataFrame({'Rate (%)':100*grid})
    for y in ['revenue','output']:
        model=smf.ols(y+' ~ x + I(x**2) + C(group_id_hash) + C(round)',z,missing='raise').fit()
        df[y]=z[y].mean()+model.params['x']*(grid-z.x.mean())+model.params['I(x ** 2)']*(grid**2-(z.x**2).mean())
    bins=z.groupby(np.floor(z.x*10).clip(upper=9).rename('Decile')).agg(Rounds=('x','size'),Rate=('effective_tax_pct','mean'),Revenue=('revenue','mean'),Output=('output','mean')).reset_index()
    return {'Fit':df,'Means':bins}

def extra_curves(d):

    z=d[d.treatment_id.eq(ONE)&d.complete_human_group.eq(1)].copy()
    z['x']=z.effective_tax_pct/100
    grid=np.linspace(0,1,1001)
    peaks=[]
    for label,col in [('Revenue','bandit_payoff_total_points'),('Output','producer_sliders_solved_recorded')]:
        z['y']=z[col]
        for name,term in [('Quadratic','x + I(x**2)'),('Natural spline','cr(x, knots=(0.25,0.50,0.75), lower_bound=0, upper_bound=1, constraints="center")')]:
            fit=smf.ols('y ~ '+term+' + C(group_id_hash) + C(round)',z).fit()

            new=z.iloc[np.zeros(len(grid),dtype=int)].copy()
            new['x']=grid
            pred=fit.predict(new).to_numpy()
            new['x']=0
            base=z.copy();base['x']=0
            pred+=fit.predict(base).mean()-fit.predict(new.iloc[:1]).iloc[0]
            j=np.argmax(pred)
            peaks.append([name,label,len(z),z.group_id_hash.nunique(),grid[j]*100,pred[j],j in (0,len(grid)-1)])
    return {'Spline sensitivity':pd.DataFrame(peaks,columns=['Model','Outcome','Rounds','Groups','Grid peak (%)','Fitted value','Boundary'])}

def effort_intervals(d):

    ids=['1b_100s_1r_1usd','1b_10s_10r_1usd','1b_10s_10r_4usd','1b_50s_1r_1usd',
         '1b_50s_5r_5usd','2b_10s_10r_1usd','2b_10s_10r_alloc_1usd',
         '2b_10s_10r_taxred_1usd','2b_10s_10r_alloc_taxred_1usd','2b_50s_1r_1usd','3b_10s_1r_1usd']
    obs=d.loc[d.producer_human.eq(1) & d.producer_effort_share.notna()]
    means=obs.groupby(['treatment_id','group_id_hash']).producer_effort_share.mean()
    rows=[]
    for i,cell in enumerate(ids):
        if cell not in means.index.get_level_values(0):continue
        values=means.loc[cell].sort_index().to_numpy()*100
        rng=np.random.default_rng(20261240+i)
        draws=rng.choice(values,size=(9999,len(values)),replace=True).mean(axis=1)
        low,high=np.quantile(draws,[.025,.975])
        rows.append([cell,len(values),values.mean()/10,low/10,high/10])
    return pd.DataFrame(rows,columns=['treatment_id','groups','mean per ten','low','high'])

KEY=['treatment_id','group_id']
FIELDS=['Age','Sex','Education','Personal Income','Household Income']
CELLS=['1b_10s_10r_1usd','2b_10s_10r_1usd']
def persons(p):
    cols=['static__'+a for a in FIELDS]
    g=p.groupby('participant_id')
    if g[KEY+['role']+cols].nunique().gt(1).any().any():
        raise ValueError('Conflicting demographics, roles or group assignment')
    return g.first().reset_index().sort_values(KEY+['role']).reset_index(drop=True)

def controls(p,pm,d,dm):

    u=persons(p)
    u=u[u.treatment_id.isin(CELLS)].copy()
    u['Age']=u.static__Age.astype(float)
    u['Female']=u.static__Sex.eq('Female').astype(float)
    u['Degree']=u.static__Education.str.startswith(('Bachelor','Master','Doctorate','Professional')).astype(float)
    u['Education withheld']=u.static__Education.eq('Prefer not to say').astype(float)
    names=['Age','Female','Degree','Education withheld']
    for field in FIELDS[3:]:
        s=u['static__'+field]
        low=s.str.replace(',','',regex=False).str.extract(r'(\d+)',expand=False).astype(float)
        if (low.isna()&~s.eq('Prefer not to say')).any():raise ValueError('Unknown income category')
        for lab,flag in [('50-99k',low.ge(50000)&low.lt(100000)),('100k+',low.ge(100000)),('withheld',low.isna())]:
            name=field+' '+lab
            u[name]=flag.astype(float);names.append(name)
    if u[names].isna().any().any():raise ValueError('Missing covariate')
    prod=u.role.eq('Producer')
    c={who:z.groupby(KEY)[names].mean() for who,z in [('Bandits',u[~prod]),('Producer',u[prod]),('All',u)]}
    rows=[]
    for sample,mask in pm.items():
        a=p[mask&p.treatment_id.isin(CELLS)].copy()
        b=d[dm[sample]&d.treatment_id.isin(CELLS)]
        a['bid']=np.where(a.role.eq('Bandit A'),a.round__tax_A,a.round__tax_B)
        a['bid']=a.bid.where(a.role.ne('Producer')&a.is_bot.eq(0))
        a['earn']=a.round__payoff.where(a.role.eq('Producer'))
        z=a.groupby(KEY+['round']).agg(bids=('bid','count'),H1=('bid','sum'),H3P=('earn','first'),H3G=('round__payoff','sum'),n=('role','size'),nb=('number_of_bandits','first'))
        z.loc[z.bids!=z.nb,'H1']=np.nan
        z.loc[z.n!=z.nb+1,'H3G']=np.nan
        for key,col,who in [('H1','claim_sum_human_pct','Bandits'),('H3P','producer_payoff_points','Producer'),('H3G','group_payoff_points','All')]:
            y=z[key].dropna().groupby(level=[0,1]).mean()
            for cell in CELLS:
                q=b.loc[b.treatment_id.eq(cell)].dropna(subset=[col])
                oracle=q.groupby('group_id_hash')[col].mean().to_numpy()
                actual=y.loc[y.index.get_level_values(0)==cell].values
                if len(oracle)!=len(actual) or not np.allclose(np.sort(oracle),np.sort(actual)) or len(q)!=z.loc[cell,key].count():
                    raise ValueError('Group outcome check: '+sample+' '+key+' '+cell)
            demo=c[who].loc[y.index].copy()
            two=(y.index.get_level_values(0)==CELLS[1]).astype(float)
            n2=int(two.sum());n1=len(y)-n2
            base=y[two==1].mean()-y[two==0].mean()
            for inc in FIELDS[3:]:
                selected=[n for n in names if n in names[:4] or n.startswith(inc)]
                X=demo[selected].copy();X.insert(0,'Two',two);X.insert(0,'Intercept',1.)
                X=X.loc[:,(X.nunique()>1)|(X.columns=='Intercept')]

                full_coef=np.linalg.lstsq(X,y,rcond=None)[0][1]
                lev=(X.to_numpy()*np.linalg.pinv(X).T).sum(axis=1)
                X=X.loc[lev<1-1e-8]
                X=X.loc[:,(X.nunique()>1)|(X.columns=='Intercept')]
                yy=y.loc[X.index]
                m2=int(X.Two.sum());m1=len(X)-m2
                status='Estimated'
                if min(m1,m2)<2:status='Insufficient variation'
                elif np.linalg.matrix_rank(X)<X.shape[1]:status='Rank deficient'
                elif np.max((X.to_numpy()*np.linalg.pinv(X).T).sum(axis=1))>1-1e-8:status='Unit leverage'
                res=[np.nan]*5
                if status=='Estimated':
                    fit=sm.OLS(yy,X).fit(cov_type='HC3',use_t=True)
                    if not np.isclose(full_coef,fit.params.Two):raise ValueError("Singleton changed treatment coefficient")
                    res=[fit.params.Two,fit.bse.Two,*fit.conf_int().loc['Two'],fit.pvalues.Two]
                    if min(m1,m2)<10:
                        res[1:]=[np.nan]*4
                        status='Descriptive only (<10 groups in an arm)'
                rows.append([sample,key,who,inc,n1,n2,base,*res,status,m1,m2,len(y)-len(yy),yy[X.Two==1].mean()-yy[X.Two==0].mean()])
    return {'Adjusted contrasts':pd.DataFrame(rows,columns=['Sample','Outcome','Covariates for','Income','1B groups','2B groups','Unadjusted','Adjusted','HC3 SE','Low 95%','High 95%','p','Status','Used 1B','Used 2B','Saturated rows','Unadjusted used'])}

CORE_OUTCOMES = [
    "claim_sum_human_pct", "claim_sum_raw_pct", "mean_individual_human_claim_pct",
    "mean_individual_raw_claim_pct", "tax_A_pct", "tax_B_pct", "applicable_tax_raw_pct",
    "applicable_tax_capped_pct", "effective_tax_raw_pct", "effective_tax_pct",
    "producer_sliders_solved_recorded", "producer_sliders_correct", "producer_effort_share",
    "producer_participated", "producer_payoff_points", "producer_payoff_human_points",
    "bandit_payoff_mean_points", "bandit_payoff_total_points", "group_payoff_points",
    "protection_pct", "protection_cost_points",
]
def add_derived(gr: pd.DataFrame) -> pd.DataFrame:
    x = gr.copy()
    nb = pd.to_numeric(x.n_bandits, errors="coerce")
    x["mean_individual_human_claim_pct"] = x.claim_sum_human_pct / nb
    x["mean_individual_raw_claim_pct"] = x.claim_sum_raw_pct / nb

    e = x.producer_effort_share
    human = x.producer_human.eq(1) & e.notna()
    x["producer_zero_effort"] = np.where(human, e.eq(0).astype(float), np.nan)
    x["producer_interior_effort"] = np.where(human, (e.gt(0) & e.lt(1)).astype(float), np.nan)
    x["producer_full_effort"] = np.where(human, e.eq(1).astype(float), np.nan)

    x["producer_positive_effort_share"] = e.where(human & e.gt(0))
    return x

def bootstrap_vertex(dat: pd.DataFrame, outcome: str, reps: int = 1999, seed: int = 20261219) -> dict:

    d = dat.dropna(subset=[outcome, "rate_fraction", "group_id", "round"]).copy()
    x = np.column_stack([d.rate_fraction, d.rate_fraction**2,
                         pd.get_dummies(d["round"], drop_first=True, dtype=float).to_numpy()])
    y = d[outcome].to_numpy(dtype=float)
    groups = pd.factorize(d.group_id)[0]
    ng = int(groups.max() + 1)
    xx, xy = [], []
    for g in range(ng):
        a, b = x[groups == g], y[groups == g]
        a, b = a - a.mean(axis=0), b - b.mean()
        xx.append(a.T @ a)
        xy.append(a.T @ b)
    xx, xy = np.asarray(xx), np.asarray(xy)
    rng = np.random.default_rng(seed)
    weights = rng.multinomial(ng, np.repeat(1/ng, ng), size=reps)
    cross = np.einsum("bg,gij->bij", weights, xx)
    rhs = weights @ xy
    peaks = []
    low, high = float(d.rate_fraction.min()), float(d.rate_fraction.max())
    for a, b in zip(cross, rhs):
        try:
            coef = np.linalg.solve(a, b)
        except np.linalg.LinAlgError:
            continue
        if not np.isfinite(coef).all():
            continue
        vertex = -coef[0] / (2*coef[1]) if coef[1] != 0 else np.nan
        if coef[1] < 0 and low < vertex < high:
            peaks.append(100*vertex)
    lo, hi = np.quantile(peaks, [.025, .975]) if peaks else (np.nan, np.nan)
    return lo,hi

def fit_coef(frame: pd.DataFrame, outcome: str, indicator: str) -> float:
    y = frame[outcome].to_numpy(float)
    x = frame[indicator].to_numpy(float)

    dummies = pd.get_dummies(frame["treatment_id"], drop_first=True, dtype=float).to_numpy()
    X = np.column_stack([np.ones(len(frame)), dummies, x])
    return float(np.linalg.lstsq(X, y, rcond=None)[0][-1])

def bootstrap(frame: pd.DataFrame, outcome: str, indicator: str, rng: np.random.Generator) -> np.ndarray:

    y = frame[outcome].to_numpy(float)
    dummies = pd.get_dummies(frame["treatment_id"], drop_first=True, dtype=float).to_numpy()
    X = np.column_stack([np.ones(len(frame)), dummies, frame[indicator].to_numpy(float)])
    treatment_rows = []
    for _, cell in frame.groupby("treatment_id", sort=True):
        group_codes, uniques = pd.factorize(cell["group_id"], sort=True)
        rows = cell.index.to_numpy()

        treatment_rows.append((rows, group_codes, len(uniques)))
    estimates = np.empty(B, dtype=float)
    for b in range(B):
        weights = np.zeros(len(frame), dtype=float)
        for rows, group_codes, n_groups in treatment_rows:
            counts = np.bincount(rng.integers(0, n_groups, size=n_groups), minlength=n_groups)
            weights[rows] = counts[group_codes]
        keep = weights > 0
        sw = np.sqrt(weights[keep])
        estimates[b] = np.linalg.lstsq(X[keep] * sw[:, None], y[keep] * sw, rcond=None)[0][-1]
    return estimates

def response_share(answer: float, prompt: str):
    p = html.unescape(re.sub(r"<[^>]+>", " ", prompt)).lower()
    if re.search(r"0\s*(?:to|-|–|—)\s*100", p):
        return answer / 100
    if re.search(r"0\s*(?:to|-|–|—)\s*10\b", p):
        return answer / 10
    return np.nan

def prompt_claim_components(prompt: str, n_bandits: int) -> list[float]:
    matches = re.findall(r"(\d+(?:\.\d+)?)\s*%", html.unescape(prompt))
    if len(matches) < n_bandits:
        return []
    return [float(v) for v in matches[:n_bandits]]


MAIN = [ONE,TWO,CHOICE,RED,BOTH]
ARMS = ['One','Two','Allocation','Reduction','Both']
SAMPLES = ['Primary','Full','Round','Game','Checks','Both']
G = 'group_id_hash'

def compare(a,b):
    test=ttest_ind(a,b,equal_var=False)
    return [a.mean()-b.mean(),*test.confidence_interval(),test.pvalue]

def model_row(fit,term,scale=1):
    return [fit.params[term]*scale,*(fit.conf_int().loc[term]*scale),fit.pvalues[term]]

def clustered(formula,z,group=G,weighted=False):
    w=1/z.groupby(group)['round'].transform('size') if weighted else np.ones(len(z))
    return smf.wls(formula,z,weights=w,missing='raise').fit(
        cov_type='cluster',cov_kwds={'groups':z[group]},use_t=True)

STATS=['Estimate','Low','High','p']

def baseline(d,dm):
    tests=[]; margins=[]
    for name,mask in zip(SAMPLES,dm.values()):
        z=d[mask & d.treatment_id.isin([ONE,TWO])].copy()
        z['individual']=z.claim_sum_human_pct/z.n_bandits
        for label,y in zip(['H1a','H1b','H3a','H3b'],['individual','claim_sum_human_pct','producer_payoff_points','group_payoff_points']):
            a,b=[z[z.treatment_id==k][[G,y]].dropna() for k in [TWO,ONE]]
            x,v=[by_group(u,y) for u in (a,b)]
            tests.append([name,label,len(x),len(v),len(a),len(b),x.mean(),v.mean(),*compare(x,v)])
        h=eligible(z)
        scopes={'Pooled':h}
        if name=='Primary':
            scopes.update({'One':h[h.two==0],'Two':h[h.two==1],'Two minus one':h,
                           'Below 100':h[h.rate<10],'Difference below 100':h[h.rate<10]})
        for scope,u in scopes.items():
            diff=scope in ['Two minus one','Difference below 100']
            for outcome in ['Share solved','Participation','Conditional effort']:
                x=u[u.active>0] if outcome=='Conditional effort' else u
                r=linear(x,outcome,diff,diff)
                row=[r[k] for k in ['estimate_pp','low','high','p']]
                margins.append([name,scope,outcome,r['groups'],len(x),*row])
                if scope=='Pooled' and outcome=='Share solved':
                    tests.append([name,'H2',r['groups'],None,len(x),None,None,None,*row])
    return (pd.DataFrame(tests,columns=['Sample','Test','Groups 2B or pooled','Groups 1B','Rounds 2B or pooled','Rounds 1B','Mean 2B','Mean 1B',*STATS]),
            pd.DataFrame(margins,columns=['Sample','Scope','Outcome','Groups','Rounds',*STATS]))

def protection(d,full=False):
    cols=CORE_OUTCOMES+['producer_zero_effort','producer_interior_effort','producer_full_effort','producer_positive_effort_share']
    outcomes=[cols[i] for i in [0,9,12,14,18]]
    rows=[];means=[]
    for sample,z in [('Primary',d),('Round',d[d.complete_human_group==1])]:
        data={arm:add_derived(z[z.treatment_id==k]).groupby(G)[cols].mean() for arm,k in zip(ARMS[1:],MAIN[1:])}
        family=[]
        for a,b in [('Allocation','Two'),('Reduction','Two'),('Both','Two'),('Allocation','Reduction'),('Allocation','Both'),('Both','Reduction')]:
            for y in cols:
                x,v=[data[k][y].dropna()*(100 if y=='producer_effort_share' else 1) for k in [a,b]]
                if min(len(x),len(v))>=2:
                    family.append([sample,a+' minus '+b,y,*compare(x,v)])
        require(len(family)==140,'Incomplete Holm family')
        adj=multipletests([r[-1] for r in family],method='holm')[1]
        for r,p in zip(family,adj):
            if full or (r[2] in outcomes and (sample=='Primary' or r[1]=='Allocation minus Reduction')):
                rows.append(r+[p,p<.05])
        if sample=='Primary':
            for k,u in data.items():
                for y in outcomes:
                    means.append([k,y,u[y].count(),u[y].mean()*(100 if y=='producer_effort_share' else 1)])
    return pd.DataFrame(means,columns=['Treatment','Outcome','Groups','Mean']),pd.DataFrame(rows,columns=['Sample','Contrast','Outcome',*STATS,'Holm p','Star'])

def time_models(d):
    z=d[d.treatment_id.isin(MAIN)&d.producer_human.eq(1)].copy()
    z['share']=100*z.producer_effort_share
    z['choice']=(z.treatment_id==CHOICE).astype(int)
    z['late']=(z['round']>5).astype(int)
    rows=[]
    for k in [ONE,TWO]:
        q=z[z.treatment_id.isin([CHOICE,k])]
        for name,u in [('Primary',q),('Omit first',q[q['round']>1]),('All ten',q[q.groupby(G)['round'].transform('size')==10])]:
            for term in ['round','late']:
                fit=clustered('share~C(group_id_hash)+'+term+'+'+term+':choice',u)
                rows.append([k,name,term,len(u),fit.params[term],fit.params[term]+fit.params[term+':choice'],*model_row(fit,term+':choice')])
    return pd.DataFrame(rows,columns=['Baseline','Sample','Term','Rounds','Baseline slope','Allocation slope',*STATS])

def dynamics(h):
    u=h.sort_values(['gid','round']).copy()
    delta=u.groupby('gid')[['round','rate','share']].diff()
    delta=delta[delta['round']==1].copy()
    delta['direction']=np.sign(delta.rate)
    delta['rate']*=10
    delta['arm']=u.treatment_id
    delta=pd.concat([delta,delta.assign(arm='Pooled')])
    agg=delta.groupby(['arm','direction']).agg(Pairs=('share','size'),Rate=('rate','mean'),Effort=('share','mean')).reset_index()
    u['late']=(u['round']>5).astype(int)
    rows=[]
    for x in ['round','late']:
        fit=clustered('share~C(gid)+C(round)+rate+rate:'+x,u,'gid',True)
        rows.append([x,*model_row(fit,'rate:'+x)])
    fit=clustered('share~C(gid)+C(round)+rate:C(round)',u,'gid',True)
    for col in fit.params.index:
        if col.startswith('rate:'):
            rows.append([col,*model_row(fit,col)])
    return agg,pd.DataFrame(rows,columns=['Term',*STATS])


def revenue(p,pm):
    rows=[]
    for label,mask in [('Primary',pm['primary']),('Both',pm['both'])]:
        a=p[mask&p.treatment_id.eq(ONE)&p.is_bot.eq(0)]
        z=a[a.role=='Bandit A'].merge(a[a.role=='Producer'][['group_id','round','round__sliders_solved']],
            on=['group_id','round'],suffixes=('_bandit',''))
        z['rate_fraction']=z.round__tax_A/100
        z['sq']=z.rate_fraction**2
        for y in ['round__payoff','round__sliders_solved']:
            f=clustered(y+'~rate_fraction+sq+C(group_id)+C(round)',z,'group_id')
            b,c=f.params[['rate_fraction','sq']]
            cov=f.cov_params().loc[['rate_fraction','sq'],['rate_fraction','sq']].values
            def tail(x,sign):
                v=np.array([1,2*x])
                return t.sf(sign*(b+2*c*x)/np.sqrt(v@cov@v),z.group_id.nunique()-1)
            rows.append([label,y,len(z),z.group_id.nunique(),b,c,-50*b/c,max(tail(z.rate_fraction.min(),1),tail(z.rate_fraction.max(),-1))])
        if label=='Primary':
            boot=bootstrap_vertex(z,'round__payoff')
    tab=pd.DataFrame(rows,columns=['Sample','Outcome','Rounds','Groups','Linear','Quadratic','Vertex (%)','Inverted U p'])
    tab.loc[0,['Peak low','Peak high']]=boot
    return tab

def choices(d):
    rows=[]
    for k in [CHOICE,BOTH]:
        x=d[(d.treatment_id==k)&d.complete_human_group.eq(1)&d.tax_A_pct.ne(d.tax_B_pct)].copy()
        x['lower']=x.allocation_choice==np.where(x.tax_A_pct<x.tax_B_pct,'A','B')
        x['both']=x.allocation_choice=='default'
        x['higher']=~(x.lower|x.both)
        u=x.groupby(G)[['lower','higher','both']].mean()
        rows.append([k,len(u),len(x),*(100*u.mean())])
    return pd.DataFrame(rows,columns=['Treatment','Groups','Rounds','Lower (%)','Higher (%)','Both (%)'])

def mechanisms(d):
    z=d[d.treatment_id.isin([RED,BOTH])].dropna(subset=['protection_pct','protection_cost_points','applicable_tax_capped_pct']).copy()
    z['rate10']=z.applicable_tax_capped_pct/10
    rows=[]
    for k,u in z.groupby('treatment_id'):
        f=smf.ols('protection_pct~rate10+C(round)',u).fit(cov_type='cluster',cov_kwds={'groups':u[G]})
        rows.append([k,'Committed share',len(u),u[G].nunique(),*model_row(f,'rate10')])
    z=d[d.complete_human_group.eq(1)&d.treatment_id.isin([CHOICE,BOTH])].sort_values([G,'round'])
    w=z.groupby(G).shift(-1)
    ok=w['round']==z['round']+1
    z,w=z[ok],w[ok]
    x=pd.concat([pd.DataFrame(dict(g=z[G],pos=i,round=z['round'],own=z['tax_'+i+'_pct'],
        rival=z['tax_'+j+'_pct'],after=w['tax_'+i+'_pct'],excluded=(z.allocation_choice==j).astype(int)))
        for i,j in [('A','B'),('B','A')]],ignore_index=True)
    x['lower']=(x.after<x.own).astype(float)
    x['match']=(x.after<=x.rival).astype(float)
    fit=clustered('lower~excluded+own+rival+C(pos)+C(g)+C(round)',x,'g',True)
    rows.append(['Pooled','Cut, linear',len(x),x.g.nunique(),*model_row(fit,'excluded',100)])
    for name,u in [('Higher',x[x.own>x.rival]),('With ties',x[x.own>=x.rival])]:
        f=smf.ols('match~excluded',u).fit(cov_type='cluster',cov_kwds={'groups':u.g})
        rows.append(['Pooled',name,len(u),u.g.nunique(),*model_row(f,'excluded',100),
                     *list(100*u.groupby('excluded').match.mean())])
    return pd.DataFrame(rows,columns=['Treatment','Outcome','Rounds or transitions','Groups',*STATS,'Selected (%)','Excluded (%)'])

B=9999
def responses(p,pm):
    rows=[]
    for name,mask in zip(SAMPLES,pm.values()):
        a=p[mask].copy()
        a['decision']=np.select([a.role.eq('Bandit '+i) for i in 'ABC'],
                                [a['round__tax_'+i] for i in 'ABC'],100*a.round__sliders_solved/a.number_of_sliders)
        a['outcome']=a.decision.where(a.is_bot==0).groupby(a.participant_id).transform('mean')
        a=a.drop_duplicates('participant_id').copy()
        text=a.fairness_terms.fillna('').str.strip().str.lower()
        a['exposed']=text.str.contains(r'\bfair(?:ness)?\b|\bunfair\b|\bequit(?:y|able)\b|\bequal(?:ity|ly)?\b').astype(int)
        a=a[~text.isin(['','n/a','na','nan'])].copy()
        a['fair']=100*a.exposed
        vals=a.filter(regex='^static__value__')
        a['value']=(vals[['static__value__benevolence','static__value__universalism']].mean(axis=1)-vals.mean(axis=1)).where(vals.notna().all(axis=1))
        rng=np.random.default_rng(17304)
        for who,u in [('All',a),('Bandit',a[a.role!='Producer']),('Producer',a[a.role=='Producer'])]:
            if name=='Primary':
                q=u.dropna(subset=['value'])
                f=clustered('fair~value+C(treatment_id)+C(role)',q,'group_id')
                rows.append([name,who,'Fairness by values',len(u),u.exposed.sum(),*model_row(f,'value')])
            if who=='All':continue
            v=u.dropna(subset=['outcome']).reset_index(drop=True)
            est=fit_coef(v,'outcome','exposed')
            stats=[est]
            if name in ('Primary','Checks'):
                draws=bootstrap(v,'outcome','exposed',rng)
                stats.extend([*np.quantile(draws,[.025,.975]),(1+(abs(draws-est)>=abs(est)).sum())/(B+1)])
            rows.append([name,who,'Decision by fairness',len(v),v.exposed.sum(),*stats])
    return pd.DataFrame(rows,columns=['Sample','Role','Outcome','N','Mentions',*STATS])

def opposite(p):
    rows=[]
    for k in [ONE,TWO]:
        x=p[p.treatment_id==k]
        prod=x[(x.role=='Producer')&(x.is_bot==0)]
        obs=prod.set_index(['group_id','round'])
        people=x[x.role!='Producer'].groupby('participant_id').last()
        pairs=[]
        for _,person in people.iterrows():
            for j,rnd in [(1,1),(2,10)]:
                prompt=person['round__dynamic_label_'+('A' if k==ONE else 'bandit_')+str(j)]
                answer=person['round__if_you_assigned_playera_'+str(j)]
                key=(person.group_id,rnd)
                if key not in obs.index or pd.isna(prompt) or pd.isna(answer):continue
                y=obs.loc[key]
                rates=prompt_claim_components(prompt,int(person.number_of_bandits))
                if rates!=[y['round__tax_'+c] for c in ('A' if k==ONE else 'AB')]:continue
                share=response_share(float(answer),prompt)
                pairs.append([person.group_id,100*share-10*y.round__sliders_solved,100*share,min(100,sum(rates))/10])
        q=pd.DataFrame(pairs,columns=['group_id','gap','share','rate']).dropna()
        rows.append([k,'Bandit effort gap (pp)',q.groupby('group_id').gap.mean().mean()])
        rows.append([k,'Stated effort per 10 pp',*model_row(clustered('share~rate',q,'group_id'),'rate')])
        if k==ONE:
            y=x[x.role=='Producer'].groupby('group_id').last().round__if_you_assigned.to_frame('claim')
            y['rate']=x[(x.role=='Bandit A')&(x.is_bot==0)].groupby('group_id').round__tax_A.mean()/10
            y['effort']=prod.groupby('group_id').round__sliders_solved.mean()
            y=y.dropna().reset_index()
            rows.append([k,'Producer claim gap (pp)',(y.claim-10*y.rate).mean()])
            for term in ['rate','effort']:
                rows.append([k,'Claim per 10 pp '+term,*model_row(clustered('claim~rate+effort',y,'group_id'),term)])
    return pd.DataFrame(rows,columns=['Treatment','Outcome',*STATS])


def tables(p,d,pm,dm):
    order=MAIN+[ORDER[i] for i in [4,1,5,0,2,10]]
    design=d.groupby('treatment_id').agg(Bandits=('n_bandits','first'),Sliders=('n_sliders','first'),
        Rounds=('n_rounds_design','first'),Bonus=('bonus_usd','first'),Groups=(G,'nunique')).loc[order]
    design['Participants']=p.groupby('treatment_id').participant_id.nunique()
    design.loc['Total',['Participants','Groups']]=design[['Participants','Groups']].sum()
    design['Mechanism']=d.groupby('treatment_id').mechanism.first()
    yield 'Table 1',design.reset_index()
    profile=profiles(d)
    table=profile['Table 2'].set_index('Cell').loc[order].reset_index()
    yield 'Table 2',table.drop(columns=['Each Bandit','Points per slider'])
    tests,margins=baseline(d,dm)
    yield 'Table 3',tests[tests.Sample=='Primary'].sort_values('Test')
    means,contrasts=protection(d)
    yield 'Table 4 means',means
    yield 'Table 4 contrasts',contrasts
    y=d[d.treatment_id.isin(MAIN)].copy()
    earnings=y.groupby(['treatment_id',G]).producer_payoff_points.mean().dropna()
    lines=[]
    for k,j in [(CHOICE,ONE),(BOTH,ONE)]:
        a,b=earnings[k],earnings[j]
        lines.append([k,j,len(a),len(b),a.mean(),b.mean(),100*(a.mean()/b.mean()-1),*compare(a,b)])
    x=d[(d['round']==1)&d.producer_human.eq(1)].groupby('treatment_id').producer_payoff_points
    a,b=x.get_group(THREE),x.get_group(TWO)
    lines.append(['3B round 1','2B round 1',len(a),len(b),a.mean(),b.mean(),np.nan,*compare(a,b)])
    yield 'Earnings',pd.DataFrame(lines,columns=['A','B','Groups A','Groups B','Mean A','Mean B','Change (%)',*STATS])
    yield 'Adjusted',controls(p,{'primary':pm['primary']},d,dm)['Adjusted contrasts'].iloc[:,:12].replace({'H1':'H1b','H3P':'H3a','H3G':'H3b'})
    full=y[y.complete_group.eq(1)].copy()
    full['cost']=full.protection_cost_points.fillna(0)
    cols=['producer_sliders_solved_recorded','cost','producer_payoff_points','bandit_payoff_total_points','group_payoff_points']
    accounts=full.groupby(['treatment_id',G])[cols].mean().groupby(level=0).mean().loc[MAIN]
    require(np.allclose(accounts.iloc[:,0]-accounts.cost,accounts.group_payoff_points),'Accounting mismatch')
    yield 'Full group accounts',accounts.reset_index()
    h=eligible(d)
    switch=[]
    for k,u in [('Pooled',h),*h.groupby('treatment_id')]:
        v=u.groupby('gid').share.agg(['min','max'])
        c=u[u.rate==10]
        switch.append([k,len(v),(v['max']==0).sum(),((v['min']==0)&(v['max']>0)).sum(),
                       ((v['min']==0)&(v['max']==100)).sum(),c.gid.nunique(),len(c),(c.share==0).sum(),(c.share==100).sum()])
    yield 'Participation',pd.DataFrame(switch,columns=['Sample','Groups','Never active','Switchers','Both extremes','Cap groups','Cap rounds','Zero at cap','Full at cap'])
    cap=[]
    for label,v in [('All rounds',h),('Final round',h[h['round']==h.n_rounds_design])]:
        u=v[v.rate==10]
        cap.append([label,u.gid.nunique(),len(u),(u.share==0).sum(),(u.share>0).sum(),(u.share==100).sum(),
                    100*(u.share==0).mean(),100*(u.share>0).mean(),100*(u.share==100).mean()])
    yield 'Confiscation',pd.DataFrame(cap,columns=['Period','Groups','Rounds','Zero','Positive','Full','Zero (%)','Positive (%)','Full (%)'])
    human=y[y.producer_human==1].copy()
    allp=d[d.producer_human==1].copy()
    s=allp.producer_effort_share
    hist=allp.assign(NoneSolved=s.eq(0),Partial=s.between(0,1,inclusive='neither'),AllSolved=s.eq(1))
    dist=100*hist.groupby(['treatment_id',G])[['NoneSolved','Partial','AllSolved']].mean().groupby(level=0).mean().loc[order]
    require(np.allclose(dist.sum(axis=1),100),'Invalid effort distribution')
    yield 'Fig 2',dist.rename_axis('Treatment').reset_index()
    grid=curves(d)
    yield 'Fig 3',grid['Fit']
    yield 'Fig 3 means',grid['Means']
    def paths(data,col):
        return data.groupby(['round','treatment_id'])[col].mean().unstack()[MAIN].set_axis(ARMS,axis=1)
    effort=100*paths(human,'producer_effort_share')
    yield 'Fig 4 and B1 effort',effort.reset_index()
    points=table.iloc[1:5].copy()
    points['Unsolved']=10-points.Effort
    points['Cost']=points.Cost.fillna(0)
    yield 'Fig 5',points[['Cell','Producer pay','Bandits total','Cost','Unsolved','Claim sum']]
    cov=effort_intervals(d).set_index('treatment_id')
    for key,mask in [('All',dm['primary']),('Effort',d.producer_human==1),('Claims',d.all_claims_human==1),
                     ('Pay',d.producer_payoff_points.notna()),*list(zip(SAMPLES[1:],list(dm.values())[1:]))]:
        cov[key]=d[mask].groupby('treatment_id')[G].nunique().reindex(cov.index,fill_value=0)
    unknown=p.groupby('treatment_id').control_initial_flags_recorded.max().eq(0)
    cov.loc[unknown[unknown].index,['Checks','Both']]=np.nan
    yield 'Table B1',cov.loc[ORDER].drop(columns='groups').reset_index()
    yield 'Table B2',tests.pivot(index='Sample',columns='Test',values='Estimate').loc[SAMPLES].reset_index()
    yield 'B2 Trends',time_models(d)
    yield 'B2 Recipients',choices(d)
    yield 'B2 Exclusion',exclusion_check(d,{'primary':dm['primary']})
    yield 'B2 Mechanisms',mechanisms(d)
    yield 'B2 Reduction',profile['B2 Rate reduction']
    yield 'Fig B1 claims',paths(y[y.all_claims_human==1],'claim_sum_human_pct').drop(columns='One').reset_index()
    base=baselines(d)
    yield 'Table B3',base['First round']
    yield 'Table B4',base['Baseline gaps'].drop(columns='Seed')
    yield 'Fig B2',base['Fig B2 Trajectories'].sort_values(['Outcome','Cell','Round'],ascending=[False,True,True])
    means=10*y[y.complete_human_group==1].groupby(['treatment_id',G]).producer_effort_share.mean()
    bins=pd.DataFrame({'Interval (%)':[f'{i}–{i+10}' for i in range(0,100,10)]})
    for k,label in zip(MAIN,ARMS):
        bins[label]=100*np.histogram(means[k].round(10),bins=np.arange(11))[0]/len(means[k])
    yield 'Fig B3',bins
    yield 'Table B5',revenue(p,pm)
    yield 'B5 Peaks',extra_curves(d)['Spline sensitivity']
    yield 'Table B6',margins
    pairs,slopes=dynamics(h)
    yield 'B6 Transitions',pairs
    slopes.loc[2:,'Term']=list(range(1,11))
    yield 'Fig B4',slopes
    yield 'B8 Role reversal',opposite(p)
    yield 'B8 Fairness',responses(p,pm)
    yield 'Quoted decisions',quoted_decisions(p)

def quoted_decisions(p):
    rows=[]
    for phrase in ['Q1','Q2','Q3','Q4','Q5']:
        match=p.excerpt_id.eq(phrase)
        keys=p.loc[match,['treatment_id','group_id']].drop_duplicates()
        require(len(keys)==1,'Ambiguous quotation: '+phrase)
        z=p.merge(keys)
        for _,r in z[z.role=='Producer'].sort_values('round').iterrows():
            rows.append([phrase,r['round'],r.round__tax_A,r.round__tax_B,r.round__allocation_choice,
                         r.round__sliders_solved,r.round__payoff])
    return pd.DataFrame(rows,columns=['Excerpt','Round','A (%)','B (%)','Recipient','Solved','Producer pay'])

def export(results):
    sections = {
        'Design': ['Table 1','Table 2'],
        'Baseline': ['Table 3','Adjusted','Participation','Confiscation'],
        'Protection': ['Table 4 means','Table 4 contrasts','Earnings','Full group accounts'],
        'Figures 2-5': ['Fig 2','Fig 4 and B1 effort','Fig 5','Fig 3 means','Fig 3'],
        'B1 Samples': ['Table B1','Table B2'],
        'B2 Decisions': ['B2 Trends','B2 Recipients','B2 Exclusion','B2 Mechanisms','B2 Reduction','Fig B1 claims'],
        'B3 Baselines': ['Table B3','Table B4','Fig B2'],
        'B4 Distribution': ['Fig B3'],
        'B5 Revenue': ['Table B5','B5 Peaks'],
        'B6-B7 Effort': ['Table B6','B6 Transitions','Fig B4'],
        'B8 Responses': ['B8 Role reversal','B8 Fairness','Quoted decisions']
    }
    labels = {
        'Table 1':'Table 1    Participants and groups. Bonus in USD per game.',
        'Table 2':'Table 2    Complete unflagged rounds. Effort and earnings per ten, rates in percent.',
        'Confiscation':'Full confiscation    Matched baseline rounds, equally weighted. Full is a subset of positive.',
        'B6 Transitions':'Consecutive eligible rounds    Mean changes in pp. Direction: −1 decrease, 0 unchanged, 1 increase.',
        'B2 Reduction':'Pre-reduction rate at cap    Both = below cap and positive Producer earnings',
        'B2 Recipients':'Unequal claims    Group-weighted recipient choices, including zero output',
        'B2 Exclusion':'Next claim decreases    Excluded minus selected, adjusted difference in pp',
        'B8 Role reversal':'Stated minus observed gaps (pp) and slopes per 10 pp',
        'Full group accounts':'Full groups    Points per round, including recorded timeouts',
        'Fig 3 means':'Figure 3    Observed bin means, 0 = [0,10), 9 = [90,100]',
        'Fig 3':'Figure 3    Fitted values, one-Bandit baseline',
        'Table 3':'Table 3    H1 and H3: Welch tests (2B minus 1B). H2: pooled FE slope per 10 pp, clustered by group.',
        'Adjusted':'Adjusted comparisons    Two minus One, HC3 standard errors',
        'Table 4 means':'Table 4A    Claims, effective rate and effort in %, earnings in points',
        'Table 4 contrasts':'Table 4B–C    Percentage points or points, Holm across 140 tests',
        'Table B2':'Table B.2    Both = Game and Checks',
        'Fig B3':'Figure B.3    Producers (%) by mean effort. Left-closed bins, last includes 100%.',
        'Fig B4':'Figure B.4    Trend, second half and round-specific slopes',
        'B2 Trends':'B.2    Allocation minus baseline (pp). Round = linear trend, late = rounds 6–10 vs 1–5.',
        'Table B1':'Table B.1    Groups by sample. Blank Checks or Both = no recorded checks. Zero = no qualifying groups.',
        'Table B3':'Table B.3    First round. Rates and shares in percent, earnings in points.',
        'Table B4':'Table B.4    2B minus 1B. Rates and shares in pp, earnings in points.',
        'Table B5':'Table B.5    Rate in fractions. Bootstrap limits conditional on an interior revenue peak.',
        'B5 Peaks':'Fitted maximum on the observed grid. Boundary values are not interior peaks.',
        'Earnings':'Producer earnings    A minus B in points. Change relative to B. Unadjusted Welch tests.',
        'Fig B2':'Figure B.2    Group means with pointwise 95% bootstrap intervals',
        'Fig 5':'Figure 5    Table 2 sample. Producer pay + Bandit pay + cost + unsolved = 10.',
        'Quoted decisions':'Quoted groups    Producer records by round. Q1–Q5 identify cases. The speaker may be a Bandit.',
        'B2 Mechanisms':'B.2    Commitment and subsequent claims, percentage points',
        'Fig 2':'Figure 2    Group-weighted decisions (%), unflagged Producer rounds',
        'Fig B1 claims':'Figure B.1    Combined claims (%)',
        'Fig 4 and B1 effort':'Figures 4 and B.1    Sliders solved (%)',
        'Participation':'Participation    Cap = effective rate of 100%',
        'B8 Fairness':'B.8    Fairness and values, percentage points',
        'Table B6':'Table B.6    Percentage points per 10 pp increase in rate'
    }
    short = dict(zip(MAIN,ARMS))
    fields = dict(zip(['claim_sum_human_pct','effective_tax_pct','producer_effort_share','producer_payoff_points',
                       'group_payoff_points','bandit_payoff_total_points','producer_sliders_solved_recorded',
                       'round__payoff','round__sliders_solved'],
                      ['Combined claims','Effective rate','Effort','Producer pay','Group pay','Bandits total',
                       'Output','Bandit revenue','Output']))
    with pd.ExcelWriter(ROOT/'.Paper.tmp.xlsx',engine='xlsxwriter',engine_kwargs={'options':{'strings_to_formulas':False,'strings_to_urls':False}}) as writer:
        book=writer.book
        title=book.add_format({'bold':True,'bg_color':'#18364C','font_color':'white','text_wrap':True,'valign':'vcenter'})
        header=book.add_format({'bold':True,'bg_color':'#DBEEEA','font_color':'#114D49','valign':'vcenter','font_size':10})
        number=book.add_format({'num_format':'0.0000'})
        prob=book.add_format({'num_format':'[<0.0001]0.00E+00;0.0000'})
        pos={}
        for page,blocks in sections.items():
            sheet=book.add_worksheet(page)
            sheet.hide_gridlines(2)
            sheet.set_tab_color('#16776B' if page.startswith('B') and page!='Baseline' else '#18364C')
            widths={}
            row=0
            for name in blocks:
                df=results[name].rename(columns=fields).copy()
                if name=='Fig 2':
                    df=df.rename(columns={'NoneSolved':'None (%)','Partial':'Some (%)','AllSolved':'All (%)'})
                if name=='Table B5':
                    df['In observed range']=df['Vertex (%)'].between(results['Fig 3'].iloc[0,0],results['Fig 3'].iloc[-1,0])
                if name=='Table B2':
                    coverage=results['Table B1'].set_index('treatment_id')
                    df.insert(1,'Groups (1B / 2B)',['Varies']+[f'{int(coverage.loc[ONE,k])} / {int(coverage.loc[TWO,k])}' for k in SAMPLES[1:]])
                if name=='Fig B4':
                    df.loc[df.index[2:],'Term']=[str(i) for i in range(1,11)]
                if name=='Table 4 contrasts':
                    df=df.rename(columns={'Star':'Holm p < 0.05'})
                if name=='Table B1':
                    df=df.rename(columns={'Pay':'P pay','All':'Recorded'})
                if name in ('Fig B2','Fig B4'):
                    val='Mean' if name=='Fig B2' else 'Estimate'
                    df['Lower error']=df[val]-df.Low
                    df['Upper error']=df.High-df[val]
                for col in df.select_dtypes(include=['object','string']):
                    df[col]=df[col].replace(fields)
                    if name not in ['Table 1','Table 2','Table B1']:
                        df[col]=df[col].replace(short)
                sheet.merge_range(row,0,row,max(4,len(df.columns)-1),labels.get(name,name),title)
                sheet.set_row(row,37)
                sheet.set_row(row+1,20)
                pos[name]=(page,row+2,row+1+len(df))
                for j,col in enumerate(df.columns):
                    sheet.write(row+1,j,str(col),header)
                    vals=df[col]
                    fmt=prob if col in ['p','Holm p','Inverted U p'] else number if vals.dtype.kind=='f' and not vals.dropna().mod(1).eq(0).all() else None
                    width=max(len(str(col))+3,14 if vals.dtype.kind in 'if' else int(vals.astype(str).str.len().max())+3)
                    widths[j]=max(widths.get(j,0),min(width,40))
                    for i,v in enumerate(vals):
                        if pd.notna(v):
                            sheet.write(row+2+i,j,v,fmt)
                row+=len(df)+4
            for j,width in widths.items():
                sheet.set_column(j,j,width)
            if page=='B1 Samples':
                sheet.merge_range(row,0,row,11,'In the 2B, 50-slider, one-round treatment no complete group qualified for Checks or Both. Table B.1 prints dashes for these zeros.',title)
                sheet.set_row(row,34)
            if page=='Design':
                sheet.merge_range(row,0,row,7,'Figure 1    Sequence of decisions (text summary)',title)
                for j,line in enumerate(['1   Roles are assigned within the treatment.','2   Bandits independently announce their claims.','3   The Producer observes the claims and selects recipients and/or commits a share to resistance where permitted.','4   The Producer works. Costs, transfers and earnings are determined, then outcomes are shown.','5   The group repeats the round as scheduled. Post-game questions follow the last round.'],1):
                    sheet.merge_range(row+j,0,row+j,7,line)
            sheet.set_landscape()
            sheet.fit_to_pages(1,0)
        charts(book,pos,results)
    os.replace(ROOT/'.Paper.tmp.xlsx',ROOT/'Paper.xlsx')

def charts(book,pos,results):
    palette=['#1E4866','#C55340','#108275','#D49730','#775394']
    def bars(page,a,b,lo,hi):
        from xlsxwriter.utility import xl_range_abs
        def ref(col):
            return "='"+page+"'!"+xl_range_abs(a,col,b,col)
        key='Fig B2' if page==pos['Fig B2'][0] else 'Fig B4'
        start=pos[key][1]
        df=results[key].iloc[a-start:b-start+1]
        center=df['Mean' if key=='Fig B2' else 'Estimate']
        return {'type':'custom','plus_values':ref(hi),'minus_values':ref(lo),
                'plus_data':(df.High-center).tolist(),'minus_data':(center-df.Low).tolist()}
    def plot(key,location,caption,cols,kind='line',offset=0):
        page,a,b=pos[key]
        a+=offset
        spec={'type':kind}
        if kind=='bar':spec['subtype']='stacked'
        chart=book.add_chart(spec)
        for i,j in enumerate(cols):
            series={'name':{'NoneSolved':'None','Partial':'Some','AllSolved':'All'}.get(results[key].columns[j],str(results[key].columns[j])),'categories':[page,a,0,b,0],'values':[page,a,j,b,j]}
            color=palette[i] if key!='Fig 5' else ['#1E4866','#C55340','#D49730','#C6D0D9'][i]
            if kind=='line':
                series['line']={'color':color,'width':2}
            else:
                series['fill']={'color':color}
                series['border']={'none':True}
            if key=='Fig B4':
                series['y_error_bars']=bars(page,a,b,5,6)
            chart.add_series(series)
        if kind=='bar':
            chart.set_y_axis({'reverse':True})
        if key=='Fig 2':
            chart.set_x_axis({'max':100})
        if key=='Fig B4':
            chart.set_x_axis({'label_position':'low'})
        chart.set_title({'name':caption,'name_font':{'size':12}})
        chart.set_legend({'position':'bottom'} if len(cols)>1 else {'none':True})
        chart.set_size({'width':665 if key=='Fig 2' else 560,'height':280})
        chart.set_chartarea({'border':{'none':True}})
        book.get_worksheet_by_name(page).insert_chart(location,chart)
    plot('Fig 2','H1','2   Producer decisions (%)',[1,2,3],'bar')
    plot('Fig 4 and B1 effort','H18','4   Sliders solved (%)',[1,2,3])
    plot('Fig 5','H35','5   Potential output (points)',[1,2,3,4],'bar')
    page,a,b=pos['Fig 3']
    _,lo,hi=pos['Fig 3 means']
    for i,key in enumerate(['Bandit revenue','Producer output']):
        chart=book.add_chart({'type':'scatter','subtype':'straight'})
        chart.add_series({'name':'Fitted','categories':[page,a,0,b,0],'values':[page,a,i+1,b,i+1],
                          'line':{'color':palette[1]},'marker':{'type':'none'}})
        chart.add_series({'name':'Observed','categories':[page,lo,2,hi,2],'values':[page,lo,i+3,hi,i+3],
                          'line':{'none':True},'marker':{'type':'circle','size':5,'fill':{'color':palette[0]}}})
        chart.set_title({'name':'3   '+key+' (points)'})
        chart.set_x_axis({'name':'Claim (%)','min':0,'max':100})
        chart.set_legend({'position':'bottom'})
        book.get_worksheet_by_name(page).insert_chart(51+17*i,7,chart)
    plot('Fig 4 and B1 effort','H86','B.1   Production (%)',[2,3,4,5])
    plot('Fig B1 claims','M1','B.1   Combined claims (%)',[1,2,3,4])
    plot('Fig B3','H1','B.3   Producers by mean effort (%)',[1,2,3,4,5],'column')
    page,start,_=pos['Fig B2']
    for i,name in enumerate(['Effort (%)','Group earnings','Claims (%)']):
        graph=book.add_chart({'type':'line'})
        for j,arm in enumerate(['One','Two']):
            a=start+20*i+10*j
            graph.add_series({'name':arm,'categories':[page,a,1,a+9,1],
                              'values':[page,a,4,a+9,4],'y_error_bars':bars(page,a,a+9,7,8),
                              'line':{'color':palette[j],'width':2}})
        graph.set_title({'name':'B.2   '+name})
        graph.set_legend({'position':'bottom'})
        graph.set_size({'width':550,'height':270})
        book.get_worksheet_by_name(page).insert_chart(17*i,10,graph)
    plot('Fig B4','L1','B.4   Effort slope by round (pp)',[1],offset=2)



def additional_analyses():
    p,d,pm,dm=load_data()
    T='treatment_id'
    samples=dict(zip(dm,SAMPLES))
    samples['both']='Game + Checks'
    sheets={}
    plots={}
    def add(name,note,data):
        require(not data.empty and not data.columns.duplicated().any(),name)
        sheets[name]=(note,data.reset_index(drop=True))
    def restricted(fn):
        return pd.concat([fn(d[m]).assign(Sample=samples[k]) for k,m in dm.items() if k in ('clean','correct','both')])
    def trend(name,z,y):
        v=z.groupby(['round',T])[y].mean().unstack().rename(columns=dict(zip(MAIN,ARMS))).reset_index()
        add(name,'Unflagged complete rounds. Each eligible group has equal weight within a round.',v)
        plots[name]=y

    z=d[d[T].isin(MAIN)&d.complete_human_group.eq(1)].copy()
    z['Active (%)']=100*z.producer_participated
    h=eligible(d)
    q=p.assign(Flagged=p.is_bot,Role=p.role.str.split().str[0])
    add('Timeouts','Flags count participant-rounds. The page that timed out is unknown.',
        q.groupby([T,'Role']).agg(People=('participant_id','nunique'),Rounds=('round','size'),Flags=('Flagged','sum'),Share=('Flagged','mean')).reset_index())
    cov=[]
    for k,m in dm.items():
        v=d[m&d[T].isin(MAIN)]
        cov.append(v.groupby(T).agg(Groups=(G,'nunique'),Rounds=('round','size'),Claims=('claim_sum_human_pct','count'),Effort=('producer_human','sum')).reindex(MAIN,fill_value=0).assign(Sample=samples[k]).reset_index())
    add('Coverage','Eligible group-round counts within each sample. Samples overlap.',pd.concat(cov))
    tests,_=baseline(d,dm)
    add('Baseline estimates','Table B.2 sensitivity estimates with 95% intervals. H2 is pooled. Other contrasts are Two minus One.',tests[tests.Sample!='Primary'].replace({'Sample':{'Both':'Game + Checks'}}))
    add('Adjusted estimates','Two minus One. Group-level HC3 estimates under alternative restrictions.',
        controls(p,{k:v for k,v in pm.items() if k!='primary'},d,dm)['Adjusted contrasts'].replace({**samples,'H1':'H1b','H3P':'H3a','H3G':'H3b'}))
    add('Full taxation','Matched decisions at a 100% rate. Rounds with positive output include full output.',
        h[h.cap==1].groupby([T,'round']).agg(Groups=('gid','nunique'),Positive=('active',lambda x:(x>0).sum()),Full=('share',lambda x:(x==100).sum()),Output_pct=('share','mean')).reset_index())
    add('Effort intervals','Group means per ten sliders with bootstrap intervals. See Guide for restrictions.',
        restricted(effort_intervals))
    add('Revenue peaks','One Bandit. Peaks on a 0–100% grid. Boundary solutions are not interior optima.',
        restricted(lambda x:extra_curves(x)['Spline sensitivity']))
    trend('Participation by round',z,'Active (%)')
    trend('Producer pay by round',z,'producer_payoff_points')

    family=protection(d,full=True)[1].drop(columns='Star')
    add('Holm tests','140 contrasts per family. Effort share in pp, other shares in fractions. Unflagged requires all roles in that round.',
        family.replace({'Sample':{'Round':'Unflagged'}}))
    add('Exclusion','Next claim decreases, excluded minus selected (pp). Consecutive unflagged rounds.',
        exclusion_check(d,{k:m for k,m in dm.items() if k in ('clean','correct','both')}).replace(samples))
    add('Recipients','Shares (%) among eligible unequal claims under alternative restrictions.',restricted(choices))
    b=z[z[T].isin([RED,BOTH])].copy()
    b['Committed']=b.protection_pct.gt(0)
    b['No cost']=b.Committed&b.protection_cost_points.eq(0)
    add('Resistance cost','Complete unflagged rounds. Zero-cost commitments are included in commitments.',
        b.groupby([T,'round']).agg(Rounds=(G,'size'),Commitments=('Committed','sum'),Zero_cost=('No cost','sum'),Mean_cost=('protection_cost_points','mean')).reset_index())
    u=h.merge(h.assign(round=h['round']-1),on=['gid','round'],suffixes=('','_next'))
    u['Change']=np.sign(u.rate_next-u.rate).map({-1:'Decrease',0:'Unchanged',1:'Increase'})
    u['Output change']=u.share_next-u.share
    u['Rate change']=10*(u.rate_next-u.rate)
    for title,key in [('Output response','Change'),('Rate response','active')]:
        add(title,'Consecutive matched rounds. Changes in pp. Active is 100 for positive current output and 0 otherwise.',
            u.groupby([T,key]).agg(Groups=('gid','nunique'),Pairs=('gid','size'),Output_change_pp=('Output change','mean'),Rate_change_pp=('Rate change','mean')).reset_index())
    trend('Effective rate by round',z,'effective_tax_pct')
    trend('Group pay by round',z,'group_payoff_points')

    r=p.drop_duplicates('participant_id').copy()
    r['Role']=np.where(r.role.eq('Producer'),'Producer','Bandit')
    r['Response']=r.fairness_terms.notna()
    r['Mention']=r.Response&r.fairness_terms.ne('none')
    f=r[r.Response].copy()
    vals=f.filter(regex='^static__value__')
    f['Relative']=(vals[['static__value__benevolence','static__value__universalism']].mean(axis=1)-vals.mean(axis=1)).where(vals.notna().all(axis=1))

    add('Response coverage','Participants counted once. Missing answers include participants who were never asked.',
        r.groupby([T,'Role']).agg(People=('participant_id','size'),Responses=('Response','sum'),Mentions=('Mention','sum')).reset_index())
    rows=[]
    for k,m in pm.items():
        y=f[f.participant_id.isin(p.loc[m,'participant_id'])]
        rows.append(y.groupby('Role').agg(People=('Mention','size'),Mentions=('Mention','sum'),Share=('Mention','mean')).assign(Sample=samples[k]).reset_index())
    add('Mentions by sample','Fraction of eligible reflections with at least one matching term. Samples overlap.',pd.concat(rows))
    add('Hypothetical decisions','Matched baselines. Gaps are descriptive. Slopes use clustered inference.',
        pd.concat([opposite(p[m]).assign(Sample=samples[k]) for k,m in pm.items() if k in ('clean','correct','both')]))

    add('Relative values','Personal value index by role and fairness mention. Complete ratings only.',
        f.groupby(['Role','Mention']).Relative.agg(['count','mean','std']).reset_index())
    rows=[]
    for k,m in pm.items():
        if k not in ('clean','correct','both'):continue
        y=f[f.participant_id.isin(p.loc[m,'participant_id'])].dropna(subset=['Relative']).copy()
        y['Fair']=100*y.Mention
        for role,v in [('All',y),*y.groupby('Role')]:
            model=clustered('Fair ~ Relative + C(treatment_id) + C(role)',v,'group_id')
            rows.append([samples[k],role,len(v),v.group_id.nunique(),*model_row(model,'Relative')])
    add('Value sensitivity','Fairness mentions (pp) per index unit, controlling for treatment and role. Group-clustered intervals. Unadjusted p-values.',
        pd.DataFrame(rows,columns=['Sample','Role','People','Groups',*STATS]))


    write_extra(sheets,plots)


def write_extra(sheets,plots):
    pages = {
        'Samples':['Timeouts','Coverage'],
        'Baseline':['Baseline estimates'],
        'Adjusted':['Adjusted estimates'],
        'Full taxation':['Full taxation'],
        'Effort':['Effort intervals'],
        'Revenue':['Revenue peaks'],
        'Holm tests':['Holm tests'],
        'Protection':['Exclusion','Recipients','Resistance cost'],
        'Transitions':['Output response','Rate response'],
        'Trends':list(plots),
        'Reflections':['Response coverage','Mentions by sample'],
        'Role reversal':['Hypothetical decisions'],
        'Values':['Relative values','Value sensitivity']
    }
    require(set(sheets)=={k for keys in pages.values() for k in keys},'Missing optional table')
    path=ROOT/'Additional.xlsx'
    with pd.ExcelWriter(path,engine='xlsxwriter') as writer:
        book=writer.book
        title=book.add_format(dict(bg_color='#18394A',font_color='white',bold=True,valign='vcenter',text_wrap=True))
        head=book.add_format(dict(bg_color='#DBEEEA',font_color='#114D49',bold=True))
        number=book.add_format({'num_format':'0.0000'})
        prob=book.add_format({'num_format':'[<0.0001]0.00E+00;0.0000'})
        for page,keys in pages.items():
            s=book.add_worksheet(page)
            s.hide_gridlines(2)
            s.freeze_panes(2 if len(keys)==1 else 0,1)
            row=0
            widths={}
            for key in keys:
                note,v=sheets[key]
                s.merge_range(row,0,row,max(5,len(v.columns)-1),key+'    '+note,title)
                s.set_row(row,36)
                s.write_row(row+1,0,v.columns.tolist(),head)
                v.to_excel(writer,sheet_name=page,startrow=row+2,header=False,index=False)
                if len(keys)==1:
                    s.autofilter(row+1,0,row+1+len(v),len(v.columns)-1)
                for j,col in enumerate(v):
                    fmt=prob if col in ('p','Holm p') else number if v[col].dtype.kind=='f' else None
                    if fmt:
                        for i,value in enumerate(v[col],row+2):
                            if pd.notna(value):s.write_number(i,j,value,fmt)
                    widths[j]=max(widths.get(j,16),len(col)+5,0 if fmt else min(47,v[col].astype(str).str.len().max()+2))
                if key in plots:
                    chart=book.add_chart({'type':'line'})
                    for j in range(1,len(v.columns)):
                        chart.add_series({'name':[page,row+1,j],'categories':[page,row+2,0,row+1+len(v),0],
                                          'values':[page,row+2,j,row+1+len(v),j]})
                    chart.set_title({'name':key})
                    chart.set_y_axis({'name':'Percent' if plots[key].endswith(('(%)','_pct')) else 'Points'})
                    chart.set_legend({'position':'bottom'})
                    chart.set_size({'width':570,'height':275})
                    s.insert_chart(row,7,chart)
                row+=len(v)+(7 if key in plots else 4)
            for j,width in widths.items():s.set_column(j,j,width)
    print(path.name)


if __name__ == '__main__':
    if args.extra:
        additional_analyses()
    else:
        reproduce_paper()
