function filterCatalog(){
  var q=(document.getElementById('q').value||'').toLowerCase();
  var f=document.querySelector('.filters button.on');
  var season=f?f.getAttribute('data-season'):'';
  document.querySelectorAll('#entries .card').forEach(function(c){
    var ok=(!season||c.getAttribute('data-season')===season)&&(!q||c.textContent.toLowerCase().indexOf(q)>-1);
    c.style.display=ok?'':'none';
  });
}
document.addEventListener('DOMContentLoaded',function(){
  var q=document.getElementById('q'); if(q) q.addEventListener('input',filterCatalog);
  document.querySelectorAll('.filters button').forEach(function(b){
    b.addEventListener('click',function(){
      document.querySelectorAll('.filters button').forEach(function(x){x.classList.remove('on')});
      b.classList.add('on'); filterCatalog();
    });
  });
});
