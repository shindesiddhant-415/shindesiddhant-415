"""Generate a 3D calendar and two animated activity grids. Python 3.10+, no packages."""
import collections
import datetime as dt
import html
import json
import math
import os
from pathlib import Path
import random
import sys
import urllib.request
import xml.etree.ElementTree as ET

OUTPUT = Path(__file__).resolve().parents[1] / 'assets' / 'contributions'
PROFILE = os.getenv('PROFILE', 'shindesiddhant-415')
AQUA, SKY, GREEN, PURPLE = '#68edf1', '#68a6ff', '#68f0b3', '#b49aff'
WHITE, MUTED, LINE, BASE = '#f0f6ff', '#9dafc9', '#233551', '#0b1425'
GREENS = ['#15243a', '#13533f', '#19845b', '#2bc278', '#76f59f']
BLUES = ['#162741', '#2050a1', '#287def', '#36b8ff', '#8ff9ff']


def public_calendar():
    query = """query($who: String!) {
      user(login: $who) {
        login
        contributionsCollection {
          contributionCalendar { weeks { contributionDays { date contributionCount } } }
        }
      }
    }"""
    req = urllib.request.Request('https://api.github.com/graphql',
        data=json.dumps({'query': query, 'variables': {'who': PROFILE}}).encode(),
        headers={'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
                 'User-Agent': 'profile-contribution-graphics', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=35) as f:
        result = json.load(f)
    if result.get('errors') or not (result.get('data') or {}).get('user'):
        raise RuntimeError('No GitHub calendar returned. Existing graphics left unchanged.')
    user = result['data']['user']
    weeks = user['contributionsCollection']['contributionCalendar']['weeks']
    days = sorted((dt.date.fromisoformat(d['date']), d['contributionCount'])
                  for w in weeks for d in w['contributionDays'])[-365:]
    if len(days) != 365 or any(d != days[0][0]+dt.timedelta(days=i) for i,(d,n) in enumerate(days)):
        raise ValueError('Expected 365 consecutive dates from GitHub.')
    # Public, owned, non-fork repositories with a detected primary language.
    languages = collections.Counter()
    for page in range(1, 101):
        url = f'https://api.github.com/users/{user["login"]}/repos?type=owner&per_page=100&page={page}'
        request = urllib.request.Request(url, headers={'User-Agent':'profile-contribution-graphics',
            'Accept':'application/vnd.github+json','Authorization':'Bearer '+os.environ['GH_TOKEN']})
        with urllib.request.urlopen(request, timeout=30) as f:
            repos = json.load(f)
        languages.update(r['language'] for r in repos if not r['fork'] and not r['private'] and r['language'])
        if len(repos) < 100:
            break
    return dict(login=user['login'], start=days[0][0].isoformat(),
                counts=[n for _, n in days], languages=dict(languages))


class Activity:
    def __init__(self, data):
        self.login = data['login']
        self.languages = data['languages']
        counts = data['counts']
        if len(counts) != 365 or any(type(n) != int or n < 0 for n in counts):
            raise ValueError('Invalid daily contribution counts')
        first = dt.date.fromisoformat(data['start'])
        offset = (first.weekday()+1) % 7
        self.days, self.months, self.weekdays = [], {}, [0]*7
        self.best = max(counts)
        self.total = sum(counts)
        self.active = sum(n > 0 for n in counts)
        current = self.longest = 0
        for i, n in enumerate(counts):
            date = first + dt.timedelta(days=i)
            week, row = divmod(i+offset, 7)
            self.days.append((date,n,week,row))
            self.weekdays[row] += n
            key = date.strftime('%Y-%m')
            self.months[key] = self.months.get(key,0) + n
            current = current+1 if n else 0
            self.longest = max(self.longest, current)
        self.current = current
        self.peak = self.days[counts.index(self.best)]
        self.dates = first.strftime('%d %b %Y') + ' – ' + self.days[-1][0].strftime('%d %b %Y')
        self.weeks = self.days[-1][2]+1

    def level(self,n):
        return 0 if not n else min(4, math.ceil(n*4/max(1,self.best)))


def num(v):
    return f'{v:.2f}'.rstrip('0').rstrip('.')


def rect(x,y,w,h,c,r=0,stroke='none',extra=''):
    return f'<rect x="{num(x)}" y="{num(y)}" width="{num(w)}" height="{num(h)}" rx="{r}" fill="{c}" stroke="{stroke}" {extra}/>'


def text(x,y,s,size=16,c=WHITE,bold=500,align='start',mono=False):
    family = 'Consolas, Liberation Mono, monospace' if mono else 'Segoe UI, Arial, sans-serif'
    return (f'<text x="{num(x)}" y="{num(y)}" fill="{c}" font-family="{family}" '
            f'font-size="{size}" font-weight="{bold}" text-anchor="{align}">{html.escape(str(s))}</text>')


def circle(x,y,r,c,stroke='none',sw=1):
    return f'<circle cx="{num(x)}" cy="{num(y)}" r="{num(r)}" fill="{c}" stroke="{stroke}" stroke-width="{sw}"/>'


def line(x,y,x2,y2,c=LINE,w=1):
    return f'<path d="M{num(x)} {num(y)}L{num(x2)} {num(y2)}" stroke="{c}" stroke-width="{w}"/>'


def poly(pts,c,stroke='none',sw=1):
    points = ' '.join(f'{num(x)},{num(y)}' for x,y in pts)
    return f'<polygon points="{points}" fill="{c}" stroke="{stroke}" stroke-width="{sw}"/>'


def header(a,title,height,accent,desc):
    rng = random.Random(415)
    stars = ''.join(circle(rng.randrange(15,1100),rng.randrange(16,height-16),rng.choice([.55,.8,1.15]),'#365270') for _ in range(100))
    return [f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="{height}" viewBox="0 0 1120 {height}" role="img" aria-labelledby="title desc">
<title id="title">{html.escape(title)} · @{html.escape(a.login)}</title>
<desc id="desc">{a.dates}. {a.total} contributions on {a.active} active days. {desc}</desc>
<defs>
<linearGradient id="bg" x2="1" y2="1"><stop stop-color="#091628"/><stop offset=".6" stop-color="#050a17"/><stop offset="1" stop-color="#0b1024"/></linearGradient>
<linearGradient id="stripe"><stop stop-color="{SKY}"/><stop offset="1" stop-color="{accent}"/></linearGradient>
<linearGradient id="metal" x2=".3" y2="1"><stop stop-color="#f4fcff"/><stop offset=".5" stop-color="#9fbde7"/><stop offset="1" stop-color="#385683"/></linearGradient>
<linearGradient id="beam" x2="0" y2="1"><stop stop-color="{accent}" stop-opacity=".55"/><stop offset="1" stop-color="{accent}" stop-opacity="0"/></linearGradient>
<radialGradient id="halo"><stop stop-color="{accent}" stop-opacity=".14"/><stop offset="1" stop-color="{accent}" stop-opacity="0"/></radialGradient>
<style>.still{{display:none}} @media(prefers-reduced-motion:reduce){{.motion{{display:none}}.still{{display:inline}}}}</style>
</defs>''',rect(1,1,1118,height-2,'url(#bg)',21,'#253a55'),
        f'<ellipse cx="905" cy="130" rx="360" ry="175" fill="url(#halo)"/><g opacity=".54">{stars}</g>',
        rect(32,31,5,52,accent,2),text(54,53,title,30,WHITE,700),
        text(54,80,'@'+a.login+'  /  '+a.dates,15,MUTED,400,'start',True)]


def summaries(a):
    return [('Contributions',f'{a.total:,}'),('Active days',a.active),('Current streak',f'{a.current}d'),('Longest streak',f'{a.longest}d')]


def month_ticks(a):
    last = -20
    result = []
    for date,n,w,r in a.days:
        if (date.day==1 or (date==a.days[0][0] and date.day<22)) and w-last>=3 and w<a.weeks-1:
            result.append((w,date.strftime('%b')))
            last = w
    return result


def skyline(a):
    s=header(a,'Contribution skyline',879,AQUA,
        'Each column is one day. Taller bars indicate more contributions. Monthly and weekday totals follow.')
    s += [text(1084,54,f'{a.total:,} contributions',26,AQUA,700,'end'),
          text(1084,79,'LAST 365 DAYS',14,MUTED,600,'end',True)]
    # Project the calendar onto a tilted plane. Scale the tallest day to 99 pixels.
    u = 942/a.weeks
    def at(w,r):
        return 126+w*u-r*11.1, 166+w*2.34+r*7.7
    widest = a.weeks
    s += [poly([at(-.7,-.7),at(widest,-.7),at(widest,7.1),at(-.7,7.1)],'#081324','#203956')]
    for d,n,w,r in a.days:
        x,y=at(w,r)
        h=99*n/max(a.best,1)
        p=[(x,y-h),(x+u-.95,y+2.2-h),(x+u-11.1,y+9.3-h),(x-10.15,y+7.1-h)]
        s.append(f'<g><title>{d}: {n}</title>')
        if n:
            for i,j,c in [(3,2,'#1e599c'),(2,1,'#103762')]:
                s.append(poly([p[i],p[j],(p[j][0],p[j][1]+h),(p[i][0],p[i][1]+h)],c,'#102948',.45))
        s += [poly(p,BLUES[a.level(n)],'#67cbe8' if n else '#22304b',.5),'</g>']
    for w,mon in month_ticks(a):
        x,y=at(w,7.2)
        s.append(text(x,y+20,mon,14,MUTED,500,'middle'))
    if a.best:
        d,n,w,r=a.peak
        x,y=at(w,r)
        x+=3; y-=94
        tx = max(220,min(1080,x+90))
        ty=max(122,y-45)
        s += [circle(x,y,11,'none',AQUA,1.5),
              f'<circle class="motion" cx="{num(x)}" cy="{num(y)}" r="11" fill="none" stroke="{AQUA}" stroke-width="2"><animate attributeName="r" values="10;22" dur="2.4s" repeatCount="indefinite"/><animate attributeName="opacity" values=".8;0" dur="2.4s" repeatCount="indefinite"/></circle>']
        if y>ty+12:
            s.append(line(x,y-11,x,ty+7,'#5fd6cc'))
        else:
            tx=min(1080,x+236)
            ty=max(y+5,116)
        s.append(text(tx,ty,f'Peak   {n:,}  ·  {d.strftime("%d %b %Y")}',16,GREEN,600,'end'))
    # Shade the calendar with a moving sweep. A still image retains every value.
    s.append('''<g class="motion"><path d="M0 140L85 151 36 340-49 329Z" fill="url(#beam)" opacity="0">
<animateTransform attributeName="transform" type="translate" values="0 0;1080 0;1080 0" keyTimes="0;.85;1" dur="12s" repeatCount="indefinite"/>
<animate attributeName="opacity" values="0;.21;.21;0;0" keyTimes="0;.12;.77;.85;1" dur="12s" repeatCount="indefinite"/></path></g>''')
    for i,(label,val) in enumerate(summaries(a)):
        x=32+i*267
        s += [rect(x,385,255,91,BASE,11,LINE),rect(x+17,385,48,3,[AQUA,SKY,GREEN,PURPLE][i],1),
              text(x+18,414,label,16,MUTED),text(x+18,455,val,32,WHITE,700)]
    s += [rect(32,491,675,226,BASE,12,LINE),text(52,524,'Contributions by month',20,WHITE,600),
          rect(721,491,367,226,BASE,12,LINE),text(742,524,'Activity by weekday',20,WHITE,600)]
    for y in (561,614,667):
        s.append(line(52,y,687,y))
    for i,(m,n) in enumerate(a.months.items()):
        step=632/len(a.months)
        x=52+step*(i+.5)
        h=107*n/max(1,max(a.months.values()))
        mon=dt.date.fromisoformat(m+'-01').strftime('%b')
        s += [rect(x-step*.31,667-h,step*.62,max(1.3,h),SKY if n else LINE,2),
              text(x,658-h,n,14,WHITE if n else MUTED,600,'middle'),text(x,694,mon,14,MUTED,400,'middle')]
    def vertex(i,k):
        return 905+math.sin(i*math.tau/7)*k,622-math.cos(i*math.tau/7)*k
    for rr in (17,34,51,68):
        s.append(poly([vertex(i,rr) for i in range(7)],'none','#30435c'))
    for i,day in enumerate(['Sun','Mon','Tue','Wed','Thu','Fri','Sat']):
        x,y=vertex(i,84)
        s += [line(905,622,*vertex(i,68)),text(x,y+5,day,13,MUTED,500,'middle')]
    pts=[vertex(i,68*n/max(1,max(a.weekdays))) for i,n in enumerate(a.weekdays)]
    s += ['<g fill-opacity=".3">',poly(pts,'#5586ff',AQUA,2),'</g>']+[circle(*p,3,AQUA) for p in pts]
    # Count repositories, not lines of code. Omit forks and undetected languages.
    s += [rect(32,732,1056,118,BASE,12,LINE),text(52,766,'Primary languages',20,WHITE,600),
          text(1068,766,'Public non-fork repositories with a detected language',15,MUTED,500,'end')]
    langs=sorted(a.languages.items(),key=lambda item:(-item[1],item[0]))
    if len(langs)>6:
        langs=langs[:5]+[('Other',sum(n for lang,n in langs[5:]))]
    start=52; count=sum(n for lang,n in langs)
    for i,(name,n) in enumerate(langs):
        color=[SKY,AQUA,PURPLE,'#fbbd78',GREEN,'#f993af'][i]
        width=1016*n/count
        label={'Jupyter Notebook':'Jupyter'}.get(name,name)
        if len(label)>13: label=label[:12]+'…'
        xx=53+i*1014/len(langs)
        s += [rect(start,785,max(.3,width-2),10,color,3),circle(xx+4,822,4.6,color),
              text(xx+16,827,f'{label}  {n}',15,WHITE,500)]
        start+=width
    if not count: s.append(text(52,813,'No public language data available.',15,MUTED))
    return '\n'.join(s+['</svg>'])

# Vector artwork, centred on the moving arm and head. Kept here so a single
# script can generate all three assets without fonts, services or packages.
BOT = '''<path d="M-15 12l6 26 7-26M15 12L9 38 2 12" fill="url(#beam)"/>
<path d="M0-18V-29M-12 7l-18-7-5-11M12 7l18-7 5-11" fill="none" stroke="#89b9df" stroke-width="4"/>
<g fill="#5df7ec" stroke="#e6ffff"><circle cy="-30" r="3"/><circle cx="-35" cy="-12" r="3"/><circle cx="35" cy="-12" r="3"/></g>
<path d="M-17 0Q-16 19-8 20H8Q16 19 17 0Z" fill="url(#metal)" stroke="#b7e7ff"/>
<circle cy="11" r="6" fill="#0b2743"/><circle cy="11" r="3" fill="#72ffdc"/>
<rect x="-21" y="-22" width="42" height="29" rx="11" fill="url(#metal)" stroke="#b8eeff" stroke-width="1.5"/>
<rect x="-16" y="-17" width="32" height="19" rx="8" fill="#081833"/>
<path d="M-8-10v5M8-10v5" stroke="#6afffb" stroke-width="4.2" stroke-linecap="round"/>
<path d="M-2-5Q0-3 2-5" fill="none" stroke="#6afffb" stroke-width="1.4"/>'''

HEAD = '''<g stroke-linejoin="round">
<path d="M7 0H20l4-3-4 3 4 3" fill="none" stroke="#fc92ca" stroke-width="1.8"/>
<path d="M-3-9-18-13l6 9M-3 9-18 13l6-9" stroke="#eeaeff" stroke-width="1.4" fill="#9659dd"/>
<path d="M-13-3-6-11 5-9 14-4 14 4 5 9-6 11-13 3Z" fill="url(#metal)" stroke="#daa0ff" stroke-width="1.7"/>
<path d="M-8 0-2-6 10-4 14 0 10 4-2 6Z" fill="#1f2355"/>
<path d="M0-5l6 2M0 5l6-2" fill="none" stroke="#7ffffa" stroke-width="2.8" stroke-linecap="round"/>
</g>'''

def timing(vals):
    return ';'.join(f'{n:.7f}' for n in vals)


def change(attr,values,times,duration,mode='linear'):
    return (f'<animate attributeName="{attr}" values="{";".join(map(str,values))}" '
            f'keyTimes="{timing(times)}" calcMode="{mode}" dur="{duration}s" repeatCount="indefinite"/>')


def grid_routes(a, snake):
    # The robot follows dates in order. The snake visits the nearest end of
    # each active week, sweeping up or down without teleporting across cells.
    step=1002/(a.weeks-1)
    def pos(w,r):
        return 70+step*w,198+18*r
    events=[]
    for w in range(a.weeks):
        active=[(pos(ww,r),n) for d,n,ww,r in a.days if w==ww and n]
        if snake and events and active and abs(events[-1][0][1]-active[-1][0][1]) < abs(events[-1][0][1]-active[0][0][1]):
            active.reverse()
        events.extend(active)
    points=[(58,252)]+[p for p,n in events]+[(1077,252)]
    lengths=[0.]
    for p1,p2 in zip(points,points[1:]):
        lengths.append(lengths[-1]+math.dist(p1,p2))
    times=[.04+.825*v/lengths[-1] for v in lengths]
    return pos,points,events,times,lengths[-1]


def tracks(points,times,dur,snake,length):
    s=[]
    x0,y0=points[0]
    if snake:
        path='M'+'L'.join(f'{num(x-x0)} {num(y-y0)}' for x,y in points)
        s += [f'<defs><path id="trail" d="{path}"/></defs>',f'<g transform="translate({x0} {y0})">']
        gap=10.3*.825/length
        for i in reversed(range(14)):
            t=i*gap
            motion=(f'<animateMotion dur="{dur}s" rotate="auto" calcMode="linear" keyPoints="0;0;1;1" '
                    f'keyTimes="{timing([0,.04+t,.865+t,1])}" repeatCount="indefinite">'
                    '<mpath xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="#trail"/></animateMotion>')
            scale=1-.048*i
            plate=(f'<g transform="scale({num(scale)})"><path d="M-9 0-4-9 6-7 9 0 6 7-4 9Z" fill="#442982" stroke="#cc91ff" stroke-width="1.3"/>'
                '<path d="M-3-8 5-6 1 0 5 6-3 8-7 0Z" fill="url(#metal)"/>'
                '<path d="M-5 0H1" stroke="#71edff" stroke-width="2"/></g>')
            s.append('<g>'+motion+(plate if i else HEAD)+'</g>')
        s.append('</g>')
    else:
        ts=timing([0]+times+[1])
        expanded=[points[0]]+points+[points[-1]]
        xx=';'.join(f'{num(x)} 131' for x,y in expanded)
        yy=';'.join(f'0 {num(y-131)}' for x,y in expanded)
        s += [f'<g transform="translate(58 131)"><animateTransform attributeName="transform" type="translate" values="{xx}" keyTimes="{ts}" dur="{dur}s" repeatCount="indefinite"/>',
              '<path d="M-3 17H3L25 191H-25Z" fill="url(#beam)" opacity=".52"/>',
              '<line x1="0" y1="16" x2="0" y2="121" stroke="#71ffe9" stroke-width="1.4">'+
              change('y2',[num(y-131) for x,y in expanded],[0]+times+[1],dur)+'</line>',
              f'<g transform="translate(0 121)"><animateTransform attributeName="transform" type="translate" values="{yy}" keyTimes="{ts}" dur="{dur}s" repeatCount="indefinite"/>',
              circle(0,0,11,'none',AQUA,2),circle(0,0,3,WHITE),'</g>',
              '<g><animateTransform attributeName="transform" type="translate" values="0 -3;0 3;0 -3" dur="1.8s" repeatCount="indefinite"/>',BOT,'</g></g>']
    return ''.join(s)


def game(a,snake=False):
    color=PURPLE if snake else AQUA
    title='Cyber serpent' if snake else 'Contribution hunter'
    desc='A mechanical snake visits active days.' if snake else 'A robot scans the weeks, collecting contributions from active days.'
    s=header(a,title,461,color,desc+' Green squares are active days. Progress resets after each pass.')
    pos,points,events,times,length=grid_routes(a,snake)
    dur=max(18,min(46,round(length/147)))
    for i,(label,val) in enumerate([('TOTAL',f'{a.total:,}'),('ACTIVE DAYS',a.active),('BEST DAY',a.best),('BEST STREAK',str(a.longest)+'d')]):
        x=528+142*i
        s.extend([rect(x,23,132,69,BASE,10,LINE),text(x+13,46,label,13,MUTED,600,'start',True),text(x+13,77,val,25,WHITE,700)])
    s += [rect(25,175,1070,153,'#050b16',12,LINE)]
    for w,month in month_ticks(a):
        s.append(text(pos(w,0)[0],354,month,14,MUTED,500,'middle'))
    for r,day in [(1,'M'),(3,'W'),(5,'F')]:
        s.append(text(44,pos(0,r)[1]+5,day,13,MUTED,500,'middle'))
    eaten={p:t for (p,n),t in zip(events,times[1:])}
    for date,n,w,r in a.days:
        x,y=pos(w,r)
        s.append(rect(x-7.4,y-7.4,14.8,14.8,GREENS[0],3))
        if n:
            t=eaten[(x,y)]
            tile=rect(x-7.4,y-7.4,14.8,14.8,GREENS[a.level(n)],3)
            s += [f'<g><title>{date}: {n}</title>',tile,
                  '<g class="motion" opacity="0">',
                  change('opacity',[0,0,1,1,0],[0,t,t+.006,.951,1],dur),
                  rect(x-7.4,y-7.4,14.8,14.8,GREENS[0],3),circle(x,y,1.8,color),'</g></g>']
    if snake:
        s += [text(47,142,'ROUTE',15,color,700,'start',True),text(121,142,'Active days from left to right',17,MUTED),
              text(1075,142,'One square per day',16,MUTED,500,'end')]
    s.append('<g class="motion">'+tracks(points,times,dur,snake,length)+'</g>')
    s.append('<g class="still" transform="translate(1064 134)">'+(HEAD if snake else BOT)+'</g>')
    s.extend([rect(28,375,1064,67,BASE,12,LINE),text(48,400,'CONTRIBUTIONS COLLECTED',14,MUTED,600,'start',True),
              rect(48,416,490,8,'#202e48',4)])
    # Discrete labels keep the counter equal to the sum of visited squares.
    s.append('<g class="motion">')
    timeline=[0]+times[1:-1]+[1]
    totals=[0]
    for p,n in events: totals.append(totals[-1]+n)
    for i,n in enumerate(totals):
        t0,t1=timeline[i:i+2]
        if len(totals)==1:
            anim=''
        elif i==0:
            anim=change('opacity',[1,0,0],[0,t1,1],dur,'discrete')
        elif i==len(totals)-1:
            anim=change('opacity',[0,1,1],[0,t0,1],dur,'discrete')
        else:
            anim=change('opacity',[0,1,0,0],[0,t0,t1,1],dur,'discrete')
        percent=round(100*n/max(1,a.total))
        s += [f'<g opacity="{int(i==0)}">',anim,text(536,401,f'{n:,} / {a.total:,}',18,color,700,'end'),
              text(575,416,f'{percent}%',22,color,700),text(675,415,f'{i} / {a.active} days',17,WHITE,600),'</g>']
    s += ['<rect x="48" y="416" width="0" height="8" rx="4" fill="url(#stripe)">',
          change('width',[num(490*n/max(1,a.total)) for n in totals+[a.total]],timeline,dur,'discrete'),
          '</rect>','</g>', '<g class="still">',text(536,399,a.total,19,WHITE,700,'end'),rect(48,416,490,8,color,4),
          text(575,415,f'{a.active} active days',18,WHITE,600),'</g>']
    for i,c in enumerate(GREENS):
        s.append(rect(921+i*19,401,15,15,c,3))
    s += [text(909,414,'Less',14,MUTED,500,'end'),text(1025,414,'More',14,MUTED)]
    return '\n'.join(s+['</svg>'])


def main():
    # An optional local JSON snapshot makes the renderer testable without a token.
    data=json.loads(Path(sys.argv[1]).read_text()) if len(sys.argv)>1 else public_calendar()
    a=Activity(data)
    images={'skyline':skyline(a),'hunter':game(a),'serpent':game(a,True)}
    for svg in images.values():
        ET.fromstring(svg)
    OUTPUT.mkdir(parents=True,exist_ok=True)
    for name,image in images.items():
        (OUTPUT/(name+'.svg')).write_text(image+'\n',encoding='utf-8')
    print(f'{a.login} | {a.dates} | {a.total} contributions | {a.active} active days')


if __name__ == '__main__':
    main()
