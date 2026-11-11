#!/usr/bin/env python3
"""Bugs plugin lifecycle against the real Omarchy shell on a private compositor.

Runs /usr/share/omarchy/shell under a private headless sway with a temporary
home and runtime directory. systemctl is replaced by a logging stub on PATH,
so the user's real services are not touched. Bugs is added with Omarchy's own
`omarchy-plugin-add` from a temporary bare clone of this checkout, then
installed, updated to a commit whose Bugs.qml reports a marker, recovered,
disabled and enabled. Prints LIFECYCLE_OK on success.

    TMPDIR=<short dir> python3 tests/check_lifecycle.py --compositor <sway> --compositor-library-path <lib>
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

PLUGIN = 'io.github.techluddite.bugs'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--compositor', required=True)
    parser.add_argument('--compositor-library-path', default='')
    parser.add_argument('--shell', default='/usr/share/omarchy')
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='bl-') as temporary, tempfile.TemporaryDirectory(prefix='r-') as run_dir:
        root, runtime = Path(temporary), Path(run_dir)
        home, stubs = root / 'home', root / 'stubs'
        for path in (home / '.config/omarchy', home / '.local/bin', stubs):
            path.mkdir(parents=True, mode=0o700)
        (stubs / 'systemctl').write_text('#!/bin/sh\necho "$@" >> "$HOME/systemctl.log"\n'
                                         '[ "$2" = is-active ] && echo inactive\nexit 0\n')
        (stubs / 'systemctl').chmod(0o755)
        (root / 'sway.conf').write_text('output * mode 1280x720\n')
        env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime), XDG_CONFIG_HOME=str(home / '.config'),
                   XDG_STATE_HOME=str(home / '.local/state'), XDG_DATA_HOME=str(home / '.local/share'),
                   XDG_CACHE_HOME=str(home / '.cache'), OMARCHY_PATH=args.shell, HYPRLAND_INSTANCE_SIGNATURE='',
                   DBUS_SESSION_BUS_ADDRESS='unix:path=/nonexistent-lifecycle-fixture', QT_QPA_PLATFORM='wayland',
                   QT_QUICK_BACKEND='software', QS_DISABLE_CRASH_HANDLER='1', LC_ALL='C.UTF-8',
                   PATH=str(stubs) + ':' + os.environ['PATH'], GIT_CONFIG_GLOBAL='/dev/null')
        git_env = dict(env, GIT_AUTHOR_NAME='fixture', GIT_AUTHOR_EMAIL='fixture@invalid',
                       GIT_COMMITTER_NAME='fixture', GIT_COMMITTER_EMAIL='fixture@invalid')

        def sh(*cmd, check=True, cwd=None):
            result = subprocess.run(list(cmd), env=git_env, cwd=cwd, capture_output=True, text=True, timeout=60)
            if check and result.returncode:
                raise RuntimeError('%s failed: %s %s' % (cmd, result.stdout[-1500:], result.stderr[-1500:]))
            return result.stdout.strip()

        # Bare origin with this checkout's working tree as the first commit.
        work = root / 'work'
        sh('git', 'clone', '-q', str(repo), str(work))
        for path in ('install.py', 'manifest.json', 'src', 'packaging', 'tests'):
            sh('cp', '-a', '--no-preserve=ownership', str(repo / path), str(work))
        sh('git', 'add', '-A', cwd=work)
        sh('git', 'commit', '-q', '--allow-empty', '-m', 'fixture A', cwd=work)
        bare = root / 'origin.git'
        sh('git', 'clone', '-q', '--bare', str(work), str(bare))
        sh('git', '-C', str(work), 'remote', 'set-url', 'origin', str(bare))

        compositor_env = dict(env, WLR_BACKENDS='headless', WLR_RENDERER='pixman', WLR_LIBINPUT_NO_DEVICES='1',
                              LD_LIBRARY_PATH=args.compositor_library_path)
        log = (root / 'compositor.log').open('w+')
        sway = subprocess.Popen([args.compositor, '-c', str(root / 'sway.conf')], env=compositor_env, stdout=log, stderr=log)
        shell = None
        try:
            for _ in range(100):
                sockets = [p for p in runtime.glob('wayland-*') if p.is_socket()]
                if sockets:
                    break
                time.sleep(.05)
            env['WAYLAND_DISPLAY'] = git_env['WAYLAND_DISPLAY'] = sockets[0].name
            shell_log = (root / 'shell.log').open('w+')
            shell = subprocess.Popen(['quickshell', '-n', '-p', args.shell + '/shell'], env=env,
                                     stdout=shell_log, stderr=shell_log)

            def ipc(*call):
                return sh('omarchy-shell', *call, check=False)

            def wait(predicate, what, seconds=20):
                deadline = time.time() + seconds
                while time.time() < deadline:
                    value = predicate()
                    if value:
                        return value
                    time.sleep(.5)
                shell_log.seek(0)
                raise RuntimeError('Timed out waiting for %s\n%s' % (what, shell_log.read()[-4000:]))

            def bugs_status():
                try:
                    return json.loads(ipc('bugs', 'status'))
                except ValueError:
                    return None

            wait(lambda: ipc('shell', 'ping'), 'the shell')
            sh('omarchy-plugin-add', 'file://' + str(bare), '--yes')
            checkout = home / '.config/omarchy/plugins' / PLUGIN
            sh('python3', str(checkout / 'install.py'), 'overlay')
            for name in ('bugs-report', 'bugs-overlay', 'bugs-status'):
                assert (home / '.local/bin' / name).resolve() == (checkout / 'src' / name).resolve(), name
            ipc('bugs', 'dashboard', 'show')
            state = wait(bugs_status, 'Bugs after install')
            assert state['visible'] and 'marker' not in state, state
            print('installed and enabled')

            # Update to a commit whose Bugs.qml reports a marker.
            service = work / 'src/ui/Bugs.qml'
            service.write_text(service.read_text().replace(
                'return JSON.stringify({visible:', 'return JSON.stringify({marker: "B", visible:'))
            sh('git', 'commit', '-q', '-am', 'fixture B', cwd=work)
            sh('git', 'push', '-q', 'origin', 'HEAD', cwd=work)
            sh('python3', str(checkout / 'install.py'), 'update')
            wait(lambda: (bugs_status() or {}).get('marker') == 'B', 'updated code to load')
            print('update loaded new code')

            sh('python3', str(checkout / 'install.py'), 'recover')
            wait(lambda: (s := bugs_status()) is not None and 'marker' not in s, 'recovered code to load')
            print('recover loaded previous code')

            sh('python3', str(checkout / 'install.py'), 'disable')
            wait(lambda: bugs_status() is None, 'Bugs to unload')
            print('disable unloaded the service')
            sh('python3', str(checkout / 'install.py'), 'enable')
            wait(bugs_status, 'Bugs after enable')
            print('enable loaded it again')
            calls = (home / 'systemctl.log').read_text()
            assert 'enable --now bugs-overlay.service' in calls and 'disable --now bugs-overlay.service' in calls, calls
            shell_log.seek(0)
            errors = [l for l in shell_log.read().splitlines() if PLUGIN in l and ('rror' in l or 'failed' in l)]
            assert not errors, errors
            print('LIFECYCLE_OK')
        finally:
            if shell:
                shell.terminate()
                shell.wait(timeout=10)
            sway.terminate()
            sway.wait(timeout=5)


if __name__ == '__main__':
    main()
