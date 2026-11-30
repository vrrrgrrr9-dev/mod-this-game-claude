"""Compile the Creator document picker with the existing Coco Android bridge."""
from pathlib import Path
from zipfile import ZipFile
import subprocess
import sys

def java(tool_dir, work):
    source = Path(__file__).resolve().parents[1] / 'android'
    stubs, classes, dex = (work / folder for folder in ('stubs', 'classes', 'dex'))
    for folder in (stubs, classes, dex):
        folder.mkdir(parents=True, exist_ok=True)
    android = tool_dir / 'android.jar'
    ecj = ['java', '-jar', str(tool_dir / 'ecj.jar'), '-8', '-warn:none']
    subprocess.run([*ecj, '-classpath', android, '-d', stubs, *sorted((source / 'stubs').rglob('*.java'))], check=True)
    jar_path = work / 'transfer.jar'
    with ZipFile(jar_path, 'w') as jar:
        subprocess.run([*ecj, '-classpath', f'{android}:{stubs}', '-d', classes,
                        *sorted((source / 'src').rglob('*.java'))], check=True)
        for path in sorted(classes.rglob('*.class')):
            jar.write(path, path.relative_to(classes))
    subprocess.run(['java', '-cp', tool_dir / 'r8.jar', 'com.android.tools.r8.D8', '--min-api', '23',
                    '--lib', android, '--classpath', stubs, '--output', dex, jar_path], check=True)
    return dex / 'classes.dex'

if __name__ == '__main__':
    print(java(Path(sys.argv[1]), Path(sys.argv[2])))
