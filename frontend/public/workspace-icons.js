// Shared, decorative SVGs. Text and aria-labels stay on the owning controls.
const VashaIcons = (() => {
  const paths = {
    home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
    analysis:'M3 3v18h18 M8 16v-5m5 5V5m5 11V8',
    map:'M2 5l7-3 6 3 7-3v17l-7 3-6-3-7 3z M9 2v17m6-14v17',
    logout:'M10 3H4v18h6 M9 12h12m-5-5 5 5-5 5',
    'shield-check':'M12 2l8 3v6q0 7-8 11-8-4-8-11V5z M8.5 12l2.5 2.5 5-5',
    work:'M3 7h18v14H3z M8 7V3h8v4 M3 12q9 4 18 0 M12 12v4',
    basic:'M4 21v-2a8 5 0 0 1 16 0v2 M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
    contact:'M2 5h20v14H2z M2 6l10 8L22 6',
    education:'M2 9l10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7',
    family:'M1 20v-2a7 5 0 0 1 14 0v2 M12 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M16 3a4 4 0 0 1 0 8m2 3q5 1 5 6',
    history:'M3 4v6h6 M3 10a9 9 0 1 1 2 8 M12 7v5l3 2',
    experience:'M19 9a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M7 14 5 22l7-3 7 3-2-8 M9 9l2 2 4-4',
    plus:'M4 12h16M12 4v16',
    'arrow-left':'M21 12H3m8-8-8 8 8 8',
    'arrow-up-right':'M5 19 19 5M6 5h13v13',
    'lock-keyhole':'M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3',
    pencil:'M4 15 16 3q1-1 2 0l3 3q1 1 0 2L9 20l-6 1z M14 5l5 5',
    paperclip:'M20 11 11 20a6 6 0 0 1-8-8l9-9a4 4 0 0 1 6 6l-9 9a2 2 0 0 1-3-3l8-8',
    overview:'M2 5h12v12H2z M14 9h4l4 5v3h-8 M9 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M20 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
    ai:'M9 5q0 6 7 8-7 2-7 8-1-6-7-8 6-2 7-8z M18 2v7m-3.5-3.5h7 M19 16v5m-2.5-2.5h5',
    pipeline:'M2 3h6v6H2z M16 3h6v6h-6z M16 15h6v6h-6z M8 6h8 M5 9v6q0 3 3 3h8',
    routing:'M8 5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0 M8 5h10a3.5 3.5 0 0 1 0 7H6a3.5 3.5 0 0 0 0 7h10 M21 19a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
    simulation:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M10 8l6 4-6 4z',
    network:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M2 12h20 M12 2q-9 10 0 20 9-10 0-20z',
    compare:'M3 5h12l-3-3m3 3-3 3 M21 19H9l3-3m-3 3 3 3 M3 12h18',
    eye:'M2 12Q12-3 22 12 12 27 2 12z M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
    database:'M3 6a9 3.5 0 1 1 18 0A9 3.5 0 1 1 3 6v12a9 3.5 0 0 0 18 0V6 M3 12a9 3.5 0 0 0 18 0',
    city:'M2 21h20 M4 21V3h10v18 M14 9h6v12 M8 7h2M8 11h2M8 15h2M17 13h.5M17 17h.5',
    pin:'M12 22S4 14 4 10a8 8 0 1 1 16 0c0 4-8 12-8 12z M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
    reset:'M3 4v6h6 M3 10a9 9 0 1 1 2 8',
    rotate:'M21 4v6h-6 M21 10a9 9 0 1 0-2 8',
    fit:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
    clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 6v6l4 2',
    info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 11v6m0-10v.5',
    alert:'M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 21h4',
    save:'M5 3h14v18l-7-5-7 5z',
    measure:'M2 16 16 2l6 6L8 22z M6 12l3 3m1-7 2 2m2-6 3 3',
    area:'M3 3h4v4H3z M17 3h4v4h-4z M17 17h4v4h-4z M3 17h4v4H3z M7 5h10M7 19h10M5 7v10M19 7v10',
    street:'M8 3 3 21M16 3l5 18M12 4v3m0 4v3m0 4v3',
    split:'M10 3a9 9 0 1 0 11 11H10z M14 2v8h8a9 9 0 0 0-8-8z',
    close:'M5 5l14 14M5 19 19 5',
    left:'M15 5l-7 7 7 7',right:'M9 5l7 7-7 7'
  };
  function svg(name){
    if(!Object.hasOwn(paths,name))return '';
    return '<svg class="va-symbol" viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="'+paths[name]+'"/></svg>';
  }
  function add(target,name){
    target.insertAdjacentHTML('afterbegin',svg(name));
    return target;
  }
  for(const control of document.querySelectorAll('.va-nav [data-nav], .va-session [data-nav="accounts"], .va-logout')){
    add(control,control.dataset.nav==='accounts'?'shield-check':control.dataset.nav);
  }
  function profile(root){
    for(const tab of root.querySelectorAll('[data-profile-tab]')){
      if(!tab.querySelector('.va-symbol'))add(tab,tab.dataset.profileTab);
    }
    const password=root.querySelector('.va-password-link');
    if(password&&!password.querySelector('.va-symbol'))add(password,'lock-keyhole');
  }
  return {svg,add,profile};
})();
