// Run with the Playwright CLI `run-code` command. Replace __OUTPUT__ with an absolute artifact directory.
async page => {
  const output = '__OUTPUT__';
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  const settle = () => page.waitForFunction(() => document.querySelector('canvas')?.dataset.settled === 'true', undefined, { timeout: 15000 });
  const resize = async size => {
    const before = Number(await page.locator('canvas').getAttribute('data-frames'));
    await page.setViewportSize(size);
    await page.waitForFunction(previous => Number(document.querySelector('canvas').dataset.frames) > previous, before);
    await settle();
  };
  const visible = count => page.waitForFunction(n => document.querySelector('canvas')?.dataset.visiblePieces === String(n), count);
  const capture = name => page.screenshot({ path: `${output}/${name}.png` });
  const assert = (value, message) => { if (!value) throw new Error(message); };
  await page.setViewportSize({ width: 1440, height: 900 });
  // The checks read the Portuguese interface; the catalog numbers come from the manifest the page serves.
  await page.evaluate(() => localStorage.setItem('fusquinha.locale', 'pt-BR'));
  await page.reload();
  const manifest = await page.evaluate(() => fetch('models/fusca-manifest.json', { cache: 'no-store' }).then(response => response.json()));
  const count = group => manifest.objects.filter(piece => piece.group === group).length;
  const view = (position, target) => page.locator('canvas').evaluate((canvas, detail) => { canvas.dispatchEvent(new CustomEvent('fusquinha:view', { detail })); }, { position, target });
  await page.locator('canvas[data-ready="true"][data-lighting="studio"]').waitFor({ timeout: 30000 });
  await page.waitForFunction(() => Number(document.querySelector('canvas').dataset.contactShadows) > 0);
  await settle();
  await capture('desktop-assembled');
  const total = Number(await page.locator('canvas').getAttribute('data-pieces'));
  assert(total === manifest.objects.length && total >= 100, `Every catalog piece must load (${total} of ${manifest.objects.length})`);
  assert(await page.locator('canvas').getAttribute('data-rig-missing') === '', 'Every animated piece must be in the catalog');
  assert((await page.locator('.catalog-bottom strong').innerText()).startsWith(`${total} `), 'The catalog must show the piece count');
  assert(await page.locator('.group-row').count() === 9, 'All nine groups must have parts');
  await view([1.55, .95, 2.75], [.35, .62, 1.45]); await page.waitForTimeout(600); await capture('desktop-front-close');
  await view([-3.3, 1.5, -4.2], [0, .65, -.5]); await page.waitForTimeout(600); await capture('desktop-rear');
  await page.getByRole('button', { name: 'Redefinir câmera', exact: true }).click(); await settle();
  assert((await page.locator('.coordinates').innerText()).includes('VITÓRIA, ES'), 'Project location must be Vitória, ES');
  assert(await page.locator('.group-row').last().evaluate(el => el.getBoundingClientRect().bottom <= el.parentElement.getBoundingClientRect().bottom), 'All nine groups must fit in the desktop catalog');
  const contactShadows = await page.locator('canvas').getAttribute('data-contact-shadows');

  assert(await page.locator('audio:not([data-sfx])').evaluate(audio => audio.paused), 'Engine sound must never autoplay');
  await page.getByRole('button', { name: 'Ligar motor', exact: true }).click();
  await page.waitForFunction(() => !document.querySelector('audio:not([data-sfx])').paused && document.querySelector('audio:not([data-sfx])').currentTime > .2 && document.querySelector('canvas').dataset.engineVibrating === 'true');
  const motion = await page.locator('canvas').getAttribute('data-engine-motion');
  await page.waitForFunction(previous => document.querySelector('canvas').dataset.engineMotion !== previous, motion);
  const crank = await page.locator('canvas').getAttribute('data-engine-crank');
  await page.waitForFunction(previous => { const now = document.querySelector('canvas').dataset.engineCrank; return now !== previous && Number(now) > 0; }, crank);
  await page.getByRole('button', { name: 'Silenciar sons', exact: true }).click();
  assert(await page.locator('audio:not([data-sfx])').evaluate(audio => audio.muted && !audio.paused), 'Muting must preserve the running engine');
  await page.getByRole('button', { name: 'Ativar sons', exact: true }).click();
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.waitForFunction(() => document.querySelector('canvas').dataset.engineVibrating === 'false');
  assert(await page.locator('audio:not([data-sfx])').evaluate(audio => !audio.paused), 'Reduced motion must preserve sound');
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.waitForFunction(() => document.querySelector('canvas').dataset.engineVibrating === 'true');
  await capture('desktop-engine-running');
  await page.locator('audio:not([data-sfx])').evaluate(audio => { audio.currentTime = audio.duration - .15; });
  await page.waitForFunction(() => document.querySelector('audio:not([data-sfx])').currentTime < 2 && !document.querySelector('audio:not([data-sfx])').paused);
  assert(await page.locator('canvas').getAttribute('data-contact-shadows') === contactShadows, 'Engine vibration must reuse the cached contact shadow');
  await page.getByRole('button', { name: 'Desligar motor', exact: true }).click();
  await page.waitForFunction(() => document.querySelector('audio:not([data-sfx])').paused && document.querySelector('canvas').dataset.engineVibrating === 'false');
  assert(await page.locator('canvas').getAttribute('data-engine-motion') === '0,0,0', 'Engine must return to its exact resting position');
  assert(await page.locator('canvas').getAttribute('data-engine-crank') === '0.000', 'Pulleys and fan must rest in the catalog pose');

  const engineRow = new RegExp(`Motor boxer ${count('engine')}$`);
  await page.getByRole('button', { name: engineRow }).click();
  const groupText = await page.locator('#detail-content').innerText();
  await page.getByRole('button', { name: 'Isolar conjunto', exact: true }).click();
  await visible(count('engine')); await settle(); await capture('desktop-engine');
  await page.getByRole('combobox', { name: 'Selecionar peça individual' }).selectOption({ index: 1 });
  await visible(1); await settle();
  const firstEngine = manifest.objects.find(piece => piece.group === 'engine');
  assert(await page.locator('.detail-panel h2').innerText() === firstEngine.label, 'The panel must name the focused piece');
  assert(await page.locator('#detail-content').innerText() === firstEngine.info && firstEngine.info !== groupText, 'The panel must show the sentence of the focused piece');
  const beforeZoom = Number(await page.locator('canvas').getAttribute('data-camera-distance'));
  await page.getByRole('button', { name: 'Aproximar', exact: true }).click();
  await page.waitForFunction(distance => Number(document.querySelector('canvas').dataset.cameraDistance) < distance, beforeZoom);
  await capture('desktop-isolated-piece');
  await page.getByRole('button', { name: 'Fechar detalhes', exact: true }).click();
  await visible(total); await settle();

  await page.getByRole('button', { name: 'Separar todas as peças', exact: true }).click();
  await page.waitForFunction(() => document.querySelector('canvas').dataset.explosion === '1.000');
  await settle(); await visible(total); await capture('desktop-all-pieces');

  const range = page.getByRole('slider', { name: 'Desmontagem', exact: true });
  await range.focus(); await range.press('Home');
  for (let i = 0; i < 4; i++) await range.press('PageUp');
  for (let i = 0; i < 5; i++) await range.press('ArrowRight');
  assert(await range.inputValue() === '45', 'Keyboard slider must reach 45%');
  await settle(); await capture('desktop-exploded-groups');
  await page.getByRole('checkbox', { name: 'Mostrar nomes dos conjuntos' }).check();
  await page.waitForFunction(() => [...document.querySelectorAll('.scene-label')].some(el => !el.hidden));
  await capture('desktop-labels');
  await page.getByRole('checkbox', { name: 'Mostrar nomes dos conjuntos' }).uncheck();
  await page.getByRole('button', { name: 'Montar Fusca', exact: true }).click();
  await page.waitForFunction(() => document.querySelector('canvas').dataset.explosion === '0.000');
  await settle();

  await page.getByRole('textbox', { name: 'Buscar uma peça' }).fill('Roda');
  const results = page.locator('.search-result');
  const wheels = manifest.objects.filter(piece => piece.label.toLocaleLowerCase('pt-BR').includes('roda')).length;
  assert(wheels >= 4 && await results.count() === wheels, 'Search must find the four wheels');
  await results.first().click();
  await page.getByRole('button', { name: 'Isolar esta peça', exact: true }).click();
  await visible(1); await settle();
  await page.getByRole('button', { name: 'Fechar detalhes', exact: true }).click();
  await page.getByRole('textbox', { name: 'Buscar uma peça' }).fill('');
  await settle();

  await page.getByRole('button', { name: 'Projeto de Victor — abrir créditos', exact: true }).click();
  assert(await page.locator('dialog').evaluate(d => d.open), 'Credits dialog must open');
  assert((await page.locator('.credits > div').first().innerText()).includes('Victor'), 'Victor must receive the first credit');
  assert(await page.locator('.brand h1').innerText() === 'fusquinha.', 'Project must be named fusquinha');
  assert((await page.locator('dialog').innerText()).includes('Tripo'), 'Model credit must be present');
  assert((await page.locator('.about-scope').innerText()).includes(`${total} peças`), 'The project note must give the piece count');
  await capture('credits');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Sobre o projeto', exact: true }).click();
  assert(await page.locator('dialog').evaluate(d => d.open), 'Header must also open credits');
  await page.keyboard.press('Escape');

  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.getByRole('button', { name: 'Girar automaticamente', exact: true }).click();
  await page.waitForFunction(() => document.querySelector('canvas').dataset.autoRotate === 'false');
  await page.getByRole('button', { name: 'Girar automaticamente', exact: true }).click();
  await page.emulateMedia({ reducedMotion: 'no-preference' });

  await resize({ width: 390, height: 844 });
  await settle(); await capture('mobile-assembled');
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'No mobile horizontal overflow');
  await page.getByRole('button', { name: 'Abrir catálogo', exact: true }).click();
  await page.getByRole('button', { name: engineRow }).click();
  await page.getByRole('button', { name: 'Isolar conjunto', exact: true }).click();
  await visible(count('engine')); await settle(); await capture('mobile-engine');
  assert(await page.evaluate(() => document.querySelector('canvas').getBoundingClientRect().bottom <= document.querySelector('.detail-panel').getBoundingClientRect().top), 'Mobile detail panel must not cover the model viewport');
  await page.getByRole('button', { name: 'Fechar detalhes', exact: true }).click();
  await page.getByRole('button', { name: 'Separar todas as peças', exact: true }).click();
  await page.waitForFunction(() => document.querySelector('canvas').dataset.explosion === '1.000');
  await settle(); await capture('mobile-all-pieces');
  await page.getByRole('button', { name: 'Montar Fusca', exact: true }).click();
  await settle();

  await resize({ width: 844, height: 390 });
  await settle(); await capture('mobile-landscape');
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'No landscape horizontal overflow');
  assert(errors.length === 0, `Browser errors: ${errors.join('; ')}`);
  return { result: 'PASS', pieces: total, checks: ['load', 'HDRI lighting', 'cached contact shadows', 'complete desktop catalog', 'ignition and sound', 'bounded vibration', 'mute', 'audio loop', 'pulleys and fan turning', 'engine stop', 'group isolation', 'piece isolation and its text', 'zoom', 'full disassembly', 'keyboard slider', 'labels', 'reassembly', 'search', 'credits and attribution order', 'reduced motion', 'mobile unobscured model', 'landscape'], errors };
}
