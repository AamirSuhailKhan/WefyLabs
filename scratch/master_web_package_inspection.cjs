const fs = require('node:fs');
const root = '/app/apps/web';
const packageJson = JSON.parse(fs.readFileSync(`${root}/package.json`, 'utf8'));
const routes = JSON.parse(fs.readFileSync(`${root}/.next/routes-manifest.json`, 'utf8'));
const result = {
  uid: process.getuid(),
  node: process.version,
  next: packageJson.dependencies.next,
  server: fs.existsSync(`${root}/server.js`),
  static: fs.existsSync(`${root}/.next/static`),
  public: fs.existsSync(`${root}/public`),
  rewrites: routes.rewrites,
};
if (result.uid === 0 || !result.server || !result.static || !result.public) throw Error('Incomplete or root-owned runtime');
const rewrites = Array.isArray(result.rewrites) ? result.rewrites : Object.values(result.rewrites).flat();
if (!rewrites.some(rule => rule.destination?.startsWith('http://api:8000/'))) throw Error('Expected absolute backend proxy missing');
fs.writeFileSync('/verification/master-web-package-inspection.json', JSON.stringify(result, null, 2));
console.log(JSON.stringify(result));
