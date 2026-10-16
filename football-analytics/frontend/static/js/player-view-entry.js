/* Preserve the current case when entering the independent player-view workspace. */
document.querySelectorAll('a[href^="/research/player-view"]').forEach(link=>link.addEventListener('click',()=>{
  const select=document.getElementById('pl-case')||document.getElementById('wp-case-select');
  const id=select?.value||new URLSearchParams(location.search).get('case_id');
  if(id){const url=new URL(link.href);url.searchParams.set('case_id',id);link.href=url.href;}
}));
