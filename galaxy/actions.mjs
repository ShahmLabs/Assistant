export const description='Control the paired Galaxy. Status reports the foreground package only. Find with package lists controls. Tap with package and exact label. Never guess coordinates. Use a dedicated action when available. Verify results with fresh evidence.';

export const parameters = {
  type:'object', additionalProperties:false, required:['action'],
  properties:{
    action:{type:'string',enum:['status','open','home','back','recents','find','tap','swipe','type','calculate']},
    label:{type:'string',description:'Exact control label for find or tap. Omit for find to list controls. Use tap with label instead of coordinates.'},
    package:{type:'string',description:'Exact Android package name. Required except for status, home and recents.'},
    x:{type:'integer',minimum:0,maximum:9999},
    y:{type:'integer',minimum:0,maximum:9999},
    count:{type:'integer',minimum:1,maximum:10,description:'For swipe only. Number of consecutive gestures.'},
    direction:{type:'string',enum:['up','down','left','right']},
    expression:{type:'string',description:'For calculate only. Arithmetic on the foreground calculator. Use digits and + - * / only. Clears the previous entry and presses equals.'},
    text:{type:'string',description:'Non-sensitive English letters, numbers and spaces only. Up to 120 characters.'},
  },
};

export const fields = {status:[],home:[],recents:[],back:['package'],open:['package'],find:['package','label'],
    tap:['package','x','y'],swipe:['package','direction'],type:['package','text'],calculate:['package','expression']};
export function validate(p) {
  if (!p || !Object.hasOwn(fields,p.action) || typeof p.action !== 'string') return false;
  const required = p.action==='open' && Object.hasOwn(p,'label') ? ['package','label']
    : p.action==='find' && !Object.hasOwn(p,'label') ? ['package']
    : p.action==='tap' && Object.hasOwn(p,'label') ? (Object.hasOwn(p,'x') ? ['package','label','x','y'] : ['package','label'])
    : p.action==='swipe' && Object.hasOwn(p,'count') ? ['package','direction','count'] : fields[p.action];
  if (Object.keys(p).length !== required.length+1) return false;
  return required.every(k => {
    const v=p[k];
    if (k==='label') return typeof v==='string' && v.length<=120 && !!v.trim() && !/[\x00-\x1f]/.test(v);
    if (k==='package') return typeof v==='string' && v.length<=160 && /^[A-Za-z]\w*(?:\.\w+)+$/.test(v);
    if (k==='expression') return typeof v==='string' && v.length<=32 && /^ *\d+(?: *[+*/-] *\d+)+ *$/.test(v);
    if (k==='text') return typeof v==='string' && /^[a-zA-Z0-9 ]{1,120}$/.test(v) && v.trim().length>0;
    if (k==='count') return Number.isInteger(v) && v>=1 && v<=10;
    if (k==='direction') return parameters.properties.direction.enum.includes(v);
    return Number.isInteger(v) && v>=0 && v<=9999;
  });
}
