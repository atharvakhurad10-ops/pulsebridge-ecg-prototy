const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const html = fs.readFileSync(require('node:path').join(__dirname,'../public/exhibit.html'),'utf8');
const code = html.split('<script>')[1].split('</script>')[0];
const dsp = code.slice(0,code.indexOf('const $='));
const checks = code.slice(code.indexOf('function checks()'),code.lastIndexOf('scenario(0);render()'));
const results = vm.runInNewContext(dsp + checks + 'checks()',{}, {timeout:5000});
assert.equal(results.length,12);
for(const [name,pass] of results){assert.ok(pass,name);console.log('PASS',name)}
