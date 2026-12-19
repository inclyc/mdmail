import os
import subprocess

repository = os.environ['GITHUB_REPOSITORY']
tag = os.environ['RELEASE_TAG']
release = subprocess.run(
    ['gh', 'release', 'view', '--repo', repository, '--json', 'isDraft', '--jq', '.isDraft', '--', tag],
    capture_output=True,
    text=True,
)

if release.returncode != 0:
    subprocess.run(
        ['gh', 'release', 'create', '--repo', repository, '--verify-tag', '--generate-notes', '--', tag],
        check=True,
    )
elif release.stdout.strip() == 'true':
    subprocess.run(
        ['gh', 'release', 'edit', '--repo', repository, '--draft=false', '--', tag],
        check=True,
    )
