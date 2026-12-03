import subprocess

user_name = 'Updater Robot'
user_email = 'robot@nowhere.invalid'


def commit(paths: list, message: str, repo: str):
    staged = subprocess.run(['git', 'diff', '--cached', '--quiet'], cwd=repo)
    if staged.returncode != 0:
        status = subprocess.run(['git', 'status'], cwd=repo, capture_output=True, text=True)
        raise Exception('Unknown staged changes found: {}'.format(status.stdout))

    subprocess.run(['git', 'add', '--'] + paths, cwd=repo, check=True)
    subprocess.run(['git', '-c', 'user.name={}'.format(user_name), '-c', 'user.email={}'.format(user_email),
                    'commit', '--message', message], cwd=repo, check=True)


def push(repo: str):
    subprocess.run(['git', 'push'], cwd=repo, check=True)
