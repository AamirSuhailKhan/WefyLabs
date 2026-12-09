// Pure defensive regression; never passes these strings to a shell.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
const rootRequire=createRequire(new URL('../../package.json',import.meta.url));
const webRequire=createRequire(new URL('../../apps/web/package.json',import.meta.url));
const quote=rootRequire('shell-quote').quote;
assert.throws(()=>quote(['echo',{comment:'synthetic comment'},'text\nSYNTHETIC_TOKEN']),TypeError);
assert.equal(typeof quote(['echo','ordinary synthetic text']),'string');
console.log('PASS shell-quote rejects a line terminator after a comment token; no shell executed');
const version=webRequire('cross-spawn/package.json').version;
assert.ok(webRequire('semver').gte(version,'7.1.1'));
console.log('PASS cross-spawn installed version meets patched advisory boundary: '+version);
