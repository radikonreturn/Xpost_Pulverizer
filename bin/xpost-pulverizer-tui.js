#!/usr/bin/env node
const { spawn } = require('child_process');
const path = require('path');

const pyScript = path.join(__dirname, '..', 'xpost_pulverizer_tui.py');
const args = process.argv.slice(2);

// Enable color in TUI by passing appropriate environment variables
const env = Object.assign({}, process.env, {
    TERM: 'xterm-256color',
    COLORTERM: 'truecolor'
});

const child = spawn('python', [pyScript, ...args], {
    stdio: 'inherit',
    env: env
});

child.on('error', (err) => {
    console.error('Failed to start Python execution. Ensure Python is installed and in your PATH.');
    process.exit(1);
});

child.on('exit', code => process.exit(code !== null ? code : 1));
