"""Public GitHub activity. Python 3.11+, standard library only."""
import json
import re
from datetime import date
from html.parser import HTMLParser
import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

USER = '7erm9I17ch'


def api(path):
    headers = {'User-Agent': 'profile-dashboard', 'Accept': 'application/vnd.github+json'}
    if token := os.getenv('GH_TOKEN'):
        headers['Authorization'] = 'Bearer ' + token
    with urlopen(Request('https://api.github.com/' + path, headers=headers), timeout=30) as response:
        return json.load(response)


def pages(path):
    page = 1
    while True:
        rows = api(f'{path}per_page=100&page={page}')
        yield from rows
        if len(rows) < 100:
            break
        page += 1


class Calendar(HTMLParser):
    """Read only the signed-out calendar's daily totals and headline."""
    def __init__(self):
        super().__init__()
        self.dates, self.labels = {}, {}
        self.target = None
        self.heading = ''

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'td' and 'data-date' in a:
            self.dates[a['id']] = date.fromisoformat(a['data-date'])
        elif tag == 'tool-tip' and a.get('for', '').startswith('contribution-day-'):
            self.target = a['for']
        elif a.get('id') == 'js-contribution-activity-description':
            self.target = 'total'

    def handle_data(self, data):
        if self.target == 'total':
            self.heading += data
        elif self.target:
            self.labels[self.target] = self.labels.get(self.target, '') + data

    def handle_endtag(self, tag):
        if tag in ('tool-tip', 'h2'):
            self.target = None

    def counts(self):
        if not 365 <= len(self.dates) <= 371 or self.dates.keys() != self.labels.keys():
            raise ValueError('Incomplete public calendar or changed GitHub markup')
        result = Counter()
        for key, day in self.dates.items():
            match = re.match(r'(No|[0-9,]+) contributions? on ', self.labels[key].strip())
            if not match:
                raise ValueError('Unknown contribution label')
            result[day] = int(match[1].replace(',', '').replace('No', '0'))
        if len(result) != len(self.dates) or (max(result)-min(result)).days+1 != len(result):
            raise ValueError('Duplicate or missing calendar dates')
        total = re.search(r'(No|[0-9,]+)\s+contributions?\s+in the last year', self.heading)
        if not total or sum(result.values()) != int(total[1].replace(',', '').replace('No','0')):
            raise ValueError('Daily counts do not match the public profile total')
        return result


def calendar():
    request = Request(f'https://github.com/users/{USER}/contributions',
                      headers={'Accept-Language': 'en', 'User-Agent': 'profile-dashboard'})
    parser = Calendar()
    with urlopen(request, timeout=30) as response:
        parser.feed(response.read().decode())
    parser.close()
    return parser.counts()


def collect(days):
    start, today = min(days), max(days)
    repos = [r for r in pages(f'users/{USER}/repos?type=owner&')
             if not r['private'] and r['owner']['login'].lower() == USER.lower()]
    originals = [r for r in repos if not r['fork']]
    languages, hours = Counter(), Counter()
    seen = set()
    for repo in originals:
        if not repo['size'] and not repo['pushed_at']:
            continue
        base = f"repos/{USER}/{repo['name']}"
        languages.update(api(base + '/languages'))
        if not repo['pushed_at'] or repo['pushed_at'][:10] < str(start):
            continue
        for row in pages(base + f'/commits?since={start}T00:00:00Z&'):
            if (row['author'] or {}).get('login','').lower() != USER.lower():
                continue
            stamp = datetime.fromisoformat(row['commit']['committer']['date']).astimezone(timezone.utc)
            if start <= stamp.date() <= today and row['sha'] not in seen:
                seen.add(row['sha'])
                hours[stamp.hour] += 1
    return len(repos), len(originals), languages, days, hours


def render(today, public, original, languages, days, hours):
    light, muted, mauve, ice = '#e0e2fa', '#adb6d2', '#d2a7c7', '#9cbfe1'
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="750" viewBox="0 0 1200 750">',
             '<title>Public development activity</title>',
             '<rect x="2" y="2" width="1196" height="746" rx="18" fill="#151821" stroke="#9297be" stroke-width="3"/>']
    def text(x,y,value,size=22,color=light,anchor='start'):
        parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="monospace" font-size="{size}" fill="{color}">{escape(str(value))}</text>')
    def rect(x,y,w,h,color='#42495f'):
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{color}"/>')
    text(36,56,'> development_activity',33)
    text(1160,54,f'PUBLIC  /  {today} UTC',21,mauve,'end')
    for y in (82,185,470):
        rect(36,y,1128,2)
    for i,(v,k) in enumerate([(sum(days.values()),'contributions'),(sum(n > 0 for n in days.values()),'active days'),(public,'public repos'),(original,'non-forks')]):
        x = 162 + 290*i
        text(x,130,v,36,ice,'middle')
        text(x,163,k,21,muted,'middle')
    text(38,225,'GitHub contributions',26,mauve)
    text(1160,225,'Last year  /  oldest to newest →',21,muted,'end')
    weekdays = Counter()
    peak = max(1, max(days.values()))
    for i in sorted(range(len(days)), key=lambda index: (index % 7, -index)):
        day = min(days) + timedelta(days=i)
        n = days[day]
        weekdays[day.weekday()] += n
        w,d = divmod(i,7)
        x,y = 55+18.6*w+17*d, 375-w+12*d
        h = 4 + round(68*(n/peak)**0.5)
        top = '#444960' if not n else (ice if n==1 else '#e4b7df' if n==peak else '#bab4ea')
        for path,color in [(f'l17 -1 v{h} l-17 1z','#8179a5' if n else '#303449'),
                           (f'l-15 -10 v{h} l15 10z','#515376' if n else '#262a39'),
                           ('l17 -1 -15 -10 -17 1z',top)]:
            parts.append(f'<path d="M{x} {y-h} {path}" fill="{color}"/>')
    text(1160,449,f'Peak day  /  {max(days.values(),default=0)} contributions',20,muted,'end')
    text(38,515,'Public code · bytes',24,mauve)
    rows = languages.most_common(3)
    total = sum(languages.values())
    if len(languages)>3:
        rows.append(('Other',total-sum(v for _,v in rows)))
    if not total:
        text(38,580,'No code detected',20,muted)
    for i,(name,count) in enumerate(rows):
        y = 554+37*i
        text(38,y,name[:18],20)
        text(376,y,f'{100*count/total:.1f}%',20,ice,'end')
        rect(38,y+7,338,6)
        rect(38,y+7,338*count/total,6,ice)
    def bars(x,title,data,count,width,labels):
        text(x,515,title,24,mauve)
        high = max(1,max(data.values(),default=0))
        text(x,553,f'Peak  /  {max(data.values(),default=0)}',19,muted)
        for i in range(count):
            h = round(97*data[i]/high)
            pos = x+i*width
            rect(pos,662-h,width-4,h,mauve if data[i]==high else ice)
            if i in labels:
                text(pos+(width-4)/2,689,labels[i],19,muted,'middle')
        rect(x,662,count*width,2)
    bars(435,'By weekday',weekdays,7,47,dict(enumerate('MTWTFSS')))
    bars(833,'Commits by hour · UTC',hours,24,14,{0:'00',6:'06',12:'12',18:'18'})
    text(38,729,'Calendar and weekdays • profile totals     Code and hours • public non-forks',19,muted)
    return '\n'.join(parts+['</svg>'])


if __name__ == '__main__':
    days = calendar()
    today = max(days)
    print(f'{sum(days.values())} contributions, {sum(n > 0 for n in days.values())} active days')
    Path('activity.svg').write_text(render(today,*collect(days)),encoding='utf-8')
