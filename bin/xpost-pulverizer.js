#!/usr/bin/env node
const { spawn } = require('child_process');
const path = require('path');

const pyScript = path.join(__dirname, '..', 'xpost_pulverizer.py');
const args = process.argv.slice(2);

const child = spawn('python', [pyScript, ...args], { stdio: 'inherit' });

child.on('error', (err) => {
    console.error('Failed to start Python execution. Ensure Python is installed and in your PATH.');
    process.exit(1);
});

child.on('exit', code => process.exit(code !== null ? code : 1));
