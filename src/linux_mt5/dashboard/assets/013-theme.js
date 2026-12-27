
(function(){
const theme=document.getElementById('theme-style'),appearance=document.getElementById('theme-appearance'),palette=document.getElementById('theme-light-palette');
let lastAppearance='light';
const variants={
 ivory:['old','light'],inverse:['old','light'],pastel:['old','light'],
 'terra-clay':['solid','light'],'sage-stone':['solid','light'],'slate-navy':['solid','dark'],
 'lagoon-glow':['glass','dark'],'amethyst-haze':['glass','dark'],'pearl-prism':['glass','light'],
 'retro-silver':['old','light'],'deep-copper':['old','dark'],'vintage-olive':['old','light']
};
function apply(){
 const original=theme.value==='original',variant=variants[theme.value];
 if(original||variant){appearance.value=original?'dark':variant[1];appearance.disabled=true;}
 else{appearance.disabled=false;appearance.value=lastAppearance;}
 document.body.dataset.theme=variant?variant[0]:theme.value;
 document.body.dataset.variant=variant?theme.value:'';
 document.body.dataset.appearance=appearance.value;
 palette.media=(!original&&appearance.value==='light')?'all':'not all';
}
theme.addEventListener('change',apply);
appearance.addEventListener('change',()=>{lastAppearance=appearance.value;apply();});
apply();
})();
