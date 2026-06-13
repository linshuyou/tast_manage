import os
import re

templates_dir = "templates"
pattern1 = re.compile(r'window\.location\.href = \'/')
pattern2 = re.compile(r'onclick="window\.location\.href=\'/')
pattern3 = re.compile(r'onclick="window\.location\.href="/')

for filename in os.listdir(templates_dir):
    if filename.endswith('.html'):
        filepath = os.path.join(templates_dir, filename)
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        new_content = content
        new_content = pattern1.sub('window.location.href = \'/templates/', new_content)
        new_content = pattern2.sub('onclick="window.location.href=\'/templates/', new_content)
        new_content = pattern3.sub('onclick="window.location.href="/templates/', new_content)

        if new_content != content:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(new_content)
            print(f"Updated: {filename}")
        else:
            print(f"No changes: {filename}")
