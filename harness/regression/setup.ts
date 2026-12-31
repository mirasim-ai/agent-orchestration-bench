// Every test run gets its own empty home directory. Add whatever switches keep your product offline.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
process.env.HOME = fs.mkdtempSync(path.join(os.tmpdir(), 'reg-'));
delete process.env.TREE;
