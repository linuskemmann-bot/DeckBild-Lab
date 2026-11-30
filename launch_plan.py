"""Pure launch-option planner: no writes to Steam or execution of shell input."""
import re, shlex
KEY='DECKBILD_LAB_BRIDGE'
# Intentionally conservative: plain assignments, optionally quoted literal values;
# no shell expansions, wrapper chains, operators, or escaped command placeholders.
VALUE=r"""(?:[A-Za-z0-9_./,:+%@=-]+|'[^'\r\n]*'|"[^"$\x60\\\r\n]*")"""
ASSIGN=re.compile(r'[A-Za-z_][A-Za-z0-9_]*='+VALUE)
ARG=re.compile(VALUE)
def plan_launch(current, bridge, action='add'):
    def result(state, options=None):
        return {'state':state,'options':options}
    if not isinstance(current,str) or len(current)>8192 or action not in ('add','remove'):
        return result('unsupported')
    if not isinstance(bridge,str) or not bridge.startswith('/') or not bridge.endswith('/render-bridge.json') or any(c in bridge for c in '\r\n\0'):
        return result('unsupported')
    if not current.strip():
        return result('ready',KEY+'='+shlex.quote(bridge)+' %command%') if action=='add' else result('unchanged',current)
    if any(c in current for c in '\r\n\0') or current.count('%command%')!=1:
        return result('unsupported')
    # Parse spans without modifying any unrelated whitespace or quoting.
    before,after=current.split('%command%')
    if before and not before[-1].isspace() or after and not after[0].isspace():
        return result('unsupported')
    def tokens(text,pattern):
        pos=0;out=[]
        while pos<len(text):
            space=re.match(r'[ \t]+',text[pos:])
            if space:pos+=space.end();continue
            m=pattern.match(text,pos)
            if not m or (m.end()<len(text) and text[m.end()] not in ' \t'):return None
            out.append((m.start(),m.end(),m.group()));pos=m.end()
        return out
    prefix=tokens(before,ASSIGN);suffix=tokens(after,ARG)
    if prefix is None or suffix is None:return result('unsupported')
    matches=[(a,b,v) for a,b,v in prefix if v.startswith(KEY+'=')]
    if len(matches)>1:return result('conflict')
    if matches:
        a,b,v=matches[0]
        try: existing=shlex.split(v)[0].split('=',1)[1]
        except (ValueError,IndexError):return result('unsupported')
        if existing!=bridge:return result('conflict')
        if action=='add':return result('unchanged',current)
        # Keep all other text, including spaces, exactly as entered.
        return result('ready',current[:a]+current[b:])
    if action=='remove':return result('unchanged',current)
    return result('ready',KEY+'='+shlex.quote(bridge)+' '+current)
