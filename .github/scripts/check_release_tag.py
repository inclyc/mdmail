import os
import tomllib
from pathlib import Path

tag = os.environ['RELEASE_TAG']
with Path('pyproject.toml').open('rb') as project:
    version = tomllib.load(project)['project']['version']

if tag.removeprefix('v') != version:
    raise SystemExit(f'Tag {tag!r} must match project version {version!r}.')
