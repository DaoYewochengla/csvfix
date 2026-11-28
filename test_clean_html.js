const fs=require('fs'),path=require('path');
const html=fs.readFileSync(path.join(__dirname,'docs','clean.html'),'utf8');
let js=html.split('<script>')[1].split('</script>')[0];
js=js.replace('})();','globalThis.__T={clean:clean,parseCSV:parseCSV,num:num,detectDelim:detectDelim};})();');
const el=()=>({onclick:null,onchange:null,value:'',checked:true,innerHTML:'',textContent:'',classList:{add(){},remove(){}},addEventListener(){},click(){},files:[],disabled:false});
global.document={getElementById:()=>el(),createElement:()=>el(),body:{appendChild(){}}};
global.window={};
global.URL={createObjectURL:()=>'blob:',revokeObjectURL(){}};
global.alert=console.log;
eval(js);
const T=globalThis.__T;

function show(name,res){
  console.log('\n=== '+name);
  if(res.error) return console.log('ERROR',res.error);
  console.log('header:',JSON.stringify(res.header));
  res.rows.forEach(r=>console.log('  ',JSON.stringify(r)));
  console.log('notes:',res.notes.map(n=>n[1]).join(' | '));
  console.log('coerced:',res.coerced.join(','),' keptText:',res.keptText.join(','));
}

// 1. messy marketing-style export
const ex=[
'Quarterly export — Sales (raw dump)',
'"Region","Customer","Order ID","Amount","Phone"',
'"North","  Ann Lee ","0001234","""1,200.50""","013800123456"',
'"North","Ann Lee","0001234","1,200.50","013800123456"',
'"","","","",""',
'"South","Bob  Chen","0001235","￥340","13900001234"',
'"Region","Customer","Order ID","Amount","Phone"',
'"South","Bob Chen","0001235","￥340","13900001234"',
'"East","C. Diaz","0001236","1,890","13900001235"',
'"East","C. Diaz","0001236"',
].join('\r\n');
show('ex dedupe=on',T.clean(ex,{trim:true,dedupe:true,blank:true,num:true}));
show('ex dedupe=off',T.clean(ex,{trim:true,dedupe:false,blank:true,num:true}));

// 2. percent + parentheses negatives + mixed
show('pct/neg',T.clean('name;growth;delta\nA;12.5%;-100\nB;3.2%;(1,200)\nC;0.0%;300\nD;;50',{trim:true,dedupe:false,blank:true,num:true}));

// 3. all numeric, no header
show('numeric no header',T.clean('1,2,3\n4,5,6\n7,8,9\n10,11,12',{trim:true,dedupe:false,blank:true,num:true}));

// 4. ragged + quotes inside field
show('quoted commas',T.clean('id,note,amt\n1,"hello, world",5\n2,"say ""hi""",6\n3,plain,7',{trim:true,dedupe:false,blank:true,num:true}));

// 5. encodings
const gbk=Buffer.from([0xC4,0xEA,0xB7,0xDD,0x2C,0xBD,0xF0,0xB6,0xEE,0x0A,0xD5,0xC5,0xC8,0xFD,0x2C,0x31,0x32,0x33,0x0A]);
try{
  const d=new TextDecoder('gb18030',{fatal:true}).decode(gbk);
  console.log('\n=== gb18030 decode ok:',JSON.stringify(d));
}catch(e){console.log('gb18030 NOT supported in node:',e.message)}

// 6. delimiter detection
console.log('\ndelim tab:',JSON.stringify(T.detectDelim('a\tb\tc\n1\t2\t3')));
console.log('delim semicolon w/ title:',JSON.stringify(T.detectDelim('Report\nname;amount\nA;5')));
console.log('num checks:',JSON.stringify([T.num('1,200.50'),T.num('￥340'),T.num('12.5%'),T.num('(1,200)'),T.num('0001234'),T.num('013800123456'),T.num('abc'),T.num('"9.99"')]));
