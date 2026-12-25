"""Version order shared by the updater and the local release builders."""
import re

_NUMBER = r'(?:0|[1-9][0-9]*)'
_TAG = re.compile(rf'v?({_NUMBER})\.({_NUMBER})\.({_NUMBER})(?:-(beta|rc)\.([1-9][0-9]*))?')
_STAGES = ('beta', 'rc', 'stable')


def version(tag):
    match = _TAG.fullmatch(tag)
    if not match:
        raise ValueError('Expected vX.Y.Z, vX.Y.Z-beta.N or vX.Y.Z-rc.N')
    major, minor, patch, stage, number = match.groups()
    return int(major), int(minor), int(patch), _STAGES.index(stage or 'stable'), int(number or 0)


def channel(tag):
    return _STAGES[version(tag)[3]]


def require_stable(tag):
    if channel(tag) != 'stable':
        raise ValueError('Steam Workshop accepts stable Apex Telemetry builds only.')
