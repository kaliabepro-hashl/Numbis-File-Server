import requests
import os
import shutil
import time

# Create a dummy folder structure
os.makedirs('test_folder/subdir', exist_ok=True)
with open('test_folder/file1.txt', 'w') as f:
    f.write('This is file 1.')
with open('test_folder/subdir/file2.txt', 'w') as f:
    f.write('This is file 2.')

# Prepare the files for upload
files_to_upload = []
base_path = 'test_folder'
for root, _, files in os.walk(base_path):
    for name in files:
        file_path = os.path.join(root, name)
        relative_path = os.path.relpath(file_path, os.getcwd())
        files_to_upload.append(('files', (relative_path, open(file_path, 'rb'))))

# Authenticate and upload
with requests.Session() as s:
    # Login
    login_data = {'username': 'admin', 'password': 'password'}
    s.post('http://localhost:5000/login', data=login_data)

    # Upload the folder
    response = s.post('http://localhost:5000/upload', files=files_to_upload)
    print(response.json())

# Give the server a moment to process
time.sleep(2)

# Clean up
for f in files_to_upload:
    f[1][1].close() # Close the file handles
shutil.rmtree('test_folder')
