import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { RGBELoader } from 'three/examples/jsm/loaders/RGBELoader.js';
import { assemblyOffset, boardCenter, createLayout, explodedBoxes, explodedCenter, fitDistance, labelAnchor, spreadLabels, viewDirection, viewDistance, viewRise } from './layout';
import { type GroupId, type Manifest, type Piece } from './catalog';
import { localGroups, localPiece, translate, type Locale } from './i18n';
import { engineMotion } from './engine-motion';
import { createContactShadow } from './contact-shadow';
import { plateLocation } from './project';
import { projectPlateUv } from './plate';
import { createVehicleRig, CRANK_CYCLE, IDLE_TURNS, type VehicleSwitches } from './vehicle-rig';
import type { LoopSound } from './vehicle-sounds';
import { createGarageFloor, fadeAtViewportEdges } from './garage-floor';

export interface SceneHandle { reset: () => void; zoom: (factor: number) => void; capture: () => void; }

// Khronos PBR Neutral tone mapping, which three 0.159 does not ship: colours stay as painted (the yellow stays
// the yellow of the palette) and only the highlights roll off. It takes the place of the renderer's custom curve.
const neutralToneMapping = `vec3 CustomToneMapping( vec3 color ) {
	color *= toneMappingExposure;
	const float startCompression = 0.8 - 0.04;
	const float desaturation = 0.15;
	float low = min( color.r, min( color.g, color.b ) );
	float offset = low < 0.08 ? low - 6.25 * low * low : 0.04;
	color -= offset;
	float peak = max( color.r, max( color.g, color.b ) );
	if ( peak < startCompression ) return color;
	float range = 1.0 - startCompression;
	float newPeak = 1.0 - range * range / ( peak + range - startCompression );
	color *= newPeak / peak;
	float grey = 1.0 - 1.0 / ( desaturation * ( peak - newPeak ) + 1.0 );
	return mix( color, vec3( newPeak ), grey );
}`;
function installNeutralToneMapping() {
  const chunk = THREE.ShaderChunk.tonemapping_pars_fragment;
  if (chunk.includes('startCompression')) return true;
  const patched = chunk.replace('vec3 CustomToneMapping( vec3 color ) { return color; }', neutralToneMapping);
  if (patched === chunk) return false;
  THREE.ShaderChunk.tonemapping_pars_fragment = patched;
  return true;
}
interface Props {
  manifest: Manifest;
  locale: Locale;
  selected: GroupId | null;
  focused: string;
  explosion: number;
  isolated: boolean;
  autoRotate: boolean;
  labels: boolean;
  wireframe: boolean;
  engineOn: boolean;
  vehicleSwitches: VehicleSwitches;
  audioClock: (name: LoopSound) => number | null;
  onSelect: (group: GroupId, id: string) => void;
  onReady: () => void;
}
interface VisualPiece {
  data: Piece; node: THREE.Object3D; home: THREE.Vector3;
  homeQuaternion: THREE.Quaternion;
  burst: THREE.Vector3; offset: THREE.Vector3; materials: THREE.MeshStandardMaterial[];
}

const VehicleScene = forwardRef<SceneHandle, Props>(function VehicleScene(props, ref) {
  const host = useRef<HTMLDivElement>(null);
  const current = useRef(props);
  current.current = props;
  const actions = useRef<SceneHandle & { update: () => void } | null>(null);
  const [status, setStatus] = useState(() => translate(props.locale, 'Preparing the yellow Beetle…', 'Preparando o amarelinho…'));
  const [error, setError] = useState('');
  useImperativeHandle(ref, () => ({
    reset: () => actions.current?.reset(),
    zoom: f => actions.current?.zoom(f),
    capture: () => actions.current?.capture(),
  }), []);

  useEffect(() => { actions.current?.update(); }, [props.selected, props.focused, props.explosion, props.isolated, props.autoRotate, props.labels, props.wireframe, props.engineOn, props.vehicleSwitches]);

  useEffect(() => {
    const container = host.current;
    if (!container) return;
    const labelNames = localGroups(props.locale);
    for (const [index, label] of [...container.querySelectorAll<HTMLButtonElement>('.scene-label')].entries()) {
      label.textContent = labelNames[index]?.name ?? '';
    }
    container.querySelector('canvas')?.setAttribute('aria-label', translate(props.locale, 'Beetle in 3D. Drag to turn and use the mouse wheel to zoom.', 'Fusca em 3D. Arraste para girar e use a roda do mouse para aproximar.'));
  }, [props.locale]);

  useEffect(() => {
    const container = host.current!;
    let disposed = false, loaded = false, raf = 0, lastFrame = 0, time = 0, transition = 0;
    let progress = 0, targetProgress = 0, cameraMoving = false, hoverId = '', frames = 0;
    let lastHover = 0, lastShadow = 0, stateKey = '', viewWidth = 1, viewHeight = 1, resizeUntil = 0;
    let contactState = '', lastContactShadow = 0, contactCaptures = 0, crank = 0, shadowPose = '0:0';
    let vehicleRig: ReturnType<typeof createVehicleRig> | null = null;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
    let renderer: THREE.WebGLRenderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'default' }); }
    catch { setError(translate(props.locale, 'The 3D view requires WebGL. Try another browser.', 'A visualização 3D precisa de WebGL. Tente abrir em outro navegador.')); return; }

    renderer.setPixelRatio(Math.min(devicePixelRatio, matchMedia('(pointer: coarse)').matches ? 1.25 : 1.5));
    // The filmic curve is only the fallback: it washes the yellow out.
    const neutral = installNeutralToneMapping();
    renderer.toneMapping = neutral ? THREE.CustomToneMapping : THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = neutral ? 1 : .8;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    renderer.shadowMap.autoUpdate = false;
    renderer.setClearColor(0x000000, 0);
    renderer.domElement.setAttribute('aria-label', translate(props.locale, 'Beetle in 3D. Drag to turn and use the mouse wheel to zoom.', 'Fusca em 3D. Arraste para girar e use a roda do mouse para aproximar.'));
    renderer.domElement.setAttribute('role', 'img');
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = null;
    const camera = new THREE.PerspectiveCamera(36, 1, .015, 250);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = .085;
    controls.minDistance = .12;
    controls.maxDistance = 150;
    controls.maxPolarAngle = Math.PI * .495;
    controls.minPolarAngle = .05;
    controls.autoRotateSpeed = .55;
    controls.enablePan = true;
    const desiredPosition = new THREE.Vector3(), desiredTarget = new THREE.Vector3();
    const room = new RoomEnvironment();
    const pmrem = new THREE.PMREMGenerator(renderer);
    const environment = pmrem.fromScene(room, .04);
    scene.environment = environment.texture;
    let studioEnvironment: THREE.WebGLRenderTarget | null = null;
    renderer.domElement.dataset.lighting = 'loading';
    new RGBELoader().load(`${import.meta.env.BASE_URL}lighting/studio_small_09_2k.hdr`, texture => {
      if (disposed) { texture.dispose(); return; }
      const garage = garageEnvironment(texture);
      studioEnvironment = pmrem.fromScene(garage, .02);
      scene.environment = studioEnvironment.texture;
      disposeObject(garage); texture.dispose();
      renderer.domElement.dataset.lighting = 'studio';
      invalidate();
    }, undefined, () => { if (!disposed) renderer.domElement.dataset.lighting = 'fallback'; });
    scene.add(new THREE.HemisphereLight(0xf7f5ed, 0x777261, .32));
    const key = new THREE.DirectionalLight(0xfff4e8, .75);
    key.position.set(-3, 7, 5); key.castShadow = true;
    key.shadow.mapSize.set(matchMedia('(pointer: coarse)').matches ? 1024 : 2048, matchMedia('(pointer: coarse)').matches ? 1024 : 2048);
    Object.assign(key.shadow.camera, { near: .1, far: 20 });
    key.shadow.bias = -.0002; key.shadow.normalBias = .006;
    key.shadow.radius = 8;
    scene.add(key);
    /** The shadow map covers the assembled car closely (sharper shadows) and opens with the exploded drawing. */
    function frameShadow(first: number) {
      const half = THREE.MathUtils.lerp(2.8, 4.7, first), view = key.shadow.camera;
      if (view.right === half) return;
      view.left = view.bottom = -half; view.right = view.top = half; view.updateProjectionMatrix();
    }
    frameShadow(0);
    const fill = new THREE.DirectionalLight(0xdce7ff, .3); fill.position.set(4, 2.5, -4); scene.add(fill);

    const platform = createGarageFloor(renderer); scene.add(platform);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), new THREE.ShadowMaterial({ color: '#5d573f', opacity: .2 }));
    floor.rotation.x = -Math.PI / 2; floor.position.y = -.005; floor.receiveShadow = true; scene.add(floor);
    // Like the floor, the shadows fade out before the edges of the picture instead of being cut by them.
    const shadowEdge = fadeAtViewportEdges(floor.material, '#include <tonemapping_fragment>', 'gl_FragColor.a');
    floor.onBeforeRender = () => { renderer.getDrawingBufferSize(shadowEdge.value); };

    const model = new THREE.Group(); scene.add(model);
    const contactShadow = createContactShadow(renderer, scene, model);
    const contactEdge = fadeAtViewportEdges(contactShadow.mesh.material, '#include <alphatest_fragment>', 'diffuseColor.a');
    contactShadow.mesh.onBeforeRender = () => { renderer.getDrawingBufferSize(contactEdge.value); };
    const plateTexture = createPlateTexture();
    plateTexture.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
    const replacedPlateMaps = new Set<THREE.Texture>();
    const pieces: VisualPiece[] = [];
    // The board of loose parts follows the proportions of the picture: it is laid out again when they change.
    let layout = createLayout(props.manifest.objects);
    let slots = new Map(layout.slots.map(s => [s.id, s]));
    function layBoard(aspect: number) {
      layout = createLayout(props.manifest.objects, aspect);
      slots = new Map(layout.slots.map(s => [s.id, s]));
      for (const part of pieces) part.offset.fromArray(slots.get(part.data.id)!.offset);
    }
    const exploded = explodedBoxes(props.manifest.objects);
    /** Share of the picture height taken by the car controls over its top edge. On a phone they span the whole
     * width, so the exploded drawing and the board are framed below them; on a wide screen they only take a corner. */
    function topReserve() {
      const controls = container.closest('.stage')?.querySelector('.vehicle-switches');
      const view = renderer.domElement.getBoundingClientRect();
      if (!controls || !view.width || !view.height) return 0;
      const box = controls.getBoundingClientRect();
      return THREE.MathUtils.clamp((box.bottom - view.top) / view.height, 0, .4) * THREE.MathUtils.clamp(box.width / (view.width * .75), 0, 1);
    }
    const objectMap = new Map<string, VisualPiece>();
    const projection = new THREE.Vector3();
    const labels = localGroups(props.locale).map(group => {
      const button = document.createElement('button');
      button.className = 'scene-label'; button.textContent = group.name; button.hidden = true;
      button.addEventListener('click', () => current.current.onSelect(group.id, ''));
      container.appendChild(button);
      // Each label points at the main piece of its group, on the side the camera starts from.
      const anchor = labelAnchor(props.manifest.objects.filter(piece => piece.group === group.id));
      return { group: group.id, button, anchor: anchor?.id ?? '', middle: anchor ? new THREE.Vector3(...anchor.center).sub(new THREE.Vector3(...(anchor.pivot ?? anchor.center))) : new THREE.Vector3() };
    });

    function invalidate() {
      if (!disposed && !raf && !document.hidden) raf = requestAnimationFrame(frame);
    }
    function fit(immediate = false) {
      const p = current.current;
      // The driver door is on the car's left (+X): look at it from that side when it opens.
      const direction = p.vehicleSwitches.doorOpen ? new THREE.Vector3(6.6, 3.4, 2.6).normalize() : viewDirection;
      if (p.isolated && p.selected && pieces.length) {
        const box = new THREE.Box3();
        for (const part of pieces) {
          if (p.focused ? part.data.id === p.focused : part.data.group === p.selected) {
            box.union(new THREE.Box3(new THREE.Vector3(...part.data.min), new THREE.Vector3(...part.data.max)));
          }
        }
        if (box.isEmpty()) return;
        box.getCenter(desiredTarget);
        const radius = Math.max(.035, box.getSize(new THREE.Vector3()).length() / 2);
        const halfAngle = Math.atan(Math.tan(camera.fov * Math.PI / 360) * Math.min(1, camera.aspect));
        const distance = radius / Math.sin(halfAngle) * 1.2;
        // What lives at the back of the car (the engine, the tail lamps) is looked at from behind, as with the lid open.
        const from = desiredTarget.z < -.9 ? new THREE.Vector3(direction.x, direction.y, -direction.z) : direction;
        desiredPosition.copy(desiredTarget).addScaledVector(from, distance);
      } else {
        const first = Math.min(p.explosion / 45, 1);
        const spread = THREE.MathUtils.smoothstep(p.explosion, 45, 100);
        const reserve = p.explosion ? topReserve() : 0;
        desiredTarget.set(0, .55, 0).lerp(explodedCenter, first).lerp(boardCenter, spread);
        const assembled = viewDistance(4.4, 2.5, camera.aspect) - 1.5;
        const grouped = fitDistance(exploded, explodedCenter, direction, camera.aspect, camera.fov, .86, .86 * (1 - reserve));
        const all = viewDistance(layout.width, layout.height / (1 - reserve), camera.aspect);
        const distance = THREE.MathUtils.lerp(THREE.MathUtils.lerp(assembled, grouped, first), all, spread);
        // The drawing sits below the controls: the camera looks a little above its centre.
        const side = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), direction).normalize();
        desiredTarget.addScaledVector(new THREE.Vector3().crossVectors(direction, side), viewRise(reserve * first, distance, camera.fov));
        desiredPosition.copy(desiredTarget).addScaledVector(direction, distance);
      }
      cameraMoving = true;
      if (immediate || reduced.matches) {
        camera.position.copy(desiredPosition); controls.target.copy(desiredTarget); controls.update(); cameraMoving = false;
      }
      invalidate();
    }

    function apply() {
      const p = current.current;
      targetProgress = p.isolated ? 0 : p.explosion / 100;
      controls.autoRotate = p.autoRotate && !reduced.matches;
      const nextKey = `${p.isolated}:${p.selected}:${p.focused}:${p.explosion}:${p.vehicleSwitches.doorOpen}`;
      if (stateKey !== nextKey) { stateKey = nextKey; fit(); }
      for (const part of pieces) {
        const selected = p.focused ? p.focused === part.data.id : p.selected === part.data.group;
        part.node.visible = !p.isolated || selected;
        for (const m of part.materials) {
          m.wireframe = p.wireframe;
          m.emissive.set(selected && !p.isolated ? '#785c16' : part.data.id === hoverId ? '#7e6628' : '#000000');
          m.emissiveIntensity = selected ? .2 : .13;
          m.userData.baseEmissive = m.emissive.getHex(); m.userData.baseEmissiveIntensity = m.emissiveIntensity;
        }
      }
      transition = performance.now() + 1300;
      renderer.shadowMap.needsUpdate = true;
      invalidate();
    }

    const loader = new GLTFLoader();
    loader.setMeshoptDecoder(MeshoptDecoder);
    loader.load(`${import.meta.env.BASE_URL}models/fusca.glb`, gltf => {
      if (disposed) { disposeObject(gltf.scene); return; }
      gltf.scene.updateMatrixWorld(true);
      for (const data of props.manifest.objects) {
        const node = gltf.scene.getObjectByName(data.id);
        if (!node) { setError(translate(current.current.locale, `Geometry for ${localPiece(data, current.current.locale)} is missing.`, `A geometria de ${data.label} está ausente.`)); disposeObject(gltf.scene); return; }
        model.attach(node);
        const materials: THREE.MeshStandardMaterial[] = [];
        // One copy of each palette material per piece, so a piece can light up on its own.
        const copies = new Map<THREE.Material, THREE.MeshStandardMaterial>();
        const displayPlate = /^plate_(front|rear)$/.test(data.id);
        node.traverse(child => {
          if (!(child instanceof THREE.Mesh)) return;
          child.userData.pieceId = data.id;
          const source = Array.isArray(child.material) ? child.material : [child.material];
          const clones = source.map(m => {
            let copy = copies.get(m);
            if (!copy) {
              copy = m.clone() as THREE.MeshStandardMaterial;
              tuneMaterial(copy);
              if (copy.name === 'plate' && displayPlate) {
                if (copy.map) replacedPlateMaps.add(copy.map);
                copy.map = plateTexture; copy.color.set('#ffffff');
                copy.roughness = .68; copy.metalness = .05;
              }
              copies.set(m, copy); materials.push(copy);
            }
            return copy;
          });
          // The display plates carry the project name: the drawing is laid flat on the face of the sheet.
          if (displayPlate && clones.some(copy => copy.map === plateTexture)) projectPlateUv(child.geometry, child.matrixWorld, new THREE.Vector3(0, 0, data.center[2] < 0 ? -1 : 1));
          const clear = clones.some(isClear);
          // Glass draws after everything else (floor and shadows included) and never hides what is behind it.
          child.castShadow = !clear; child.receiveShadow = !clear; child.renderOrder = clear ? 5 : 0;
          // Parts are closed shells: letting only the faces turned away from the light cast keeps lit paint free of shadow stripes.
          for (const copy of clones) copy.shadowSide = THREE.BackSide;
          child.material = Array.isArray(child.material) ? clones : clones[0];
        });
        const visual = { data, node, home: node.position.clone(), homeQuaternion: node.quaternion.clone(), burst: assemblyOffset(data), offset: new THREE.Vector3(...slots.get(data.id)!.offset), materials };
        pieces.push(visual); objectMap.set(data.id, visual);
      }
      vehicleRig = createVehicleRig(scene, pieces);
      if (vehicleRig.missing.length) console.warn(`Fusquinha: peças de animação ausentes no catálogo: ${vehicleRig.missing.join(', ')}`);
      renderer.domElement.dataset.rigMissing = vehicleRig.missing.join(' ');
      loaded = true; setStatus('');
      renderer.domElement.dataset.pieces = String(pieces.length);
      renderer.domElement.dataset.ready = 'true';
      apply(); fit(true); current.current.onReady();
    }, event => {
      if (!disposed && event.total) setStatus(translate(current.current.locale, `Preparing the yellow Beetle… ${Math.round(event.loaded / event.total * 100)}%`, `Preparando o amarelinho… ${Math.round(event.loaded / event.total * 100)}%`));
    }, () => {
      if (!disposed) setError(translate(current.current.locale, 'The Beetle could not load. Reload the page to try again.', 'Não foi possível carregar o Fusca. Recarregue a página para tentar novamente.'));
    });

    const resize = () => {
      const width = Math.max(1, container.clientWidth), height = Math.max(1, container.clientHeight);
      if (width === viewWidth && height === viewHeight) return;
      viewWidth = width; viewHeight = height;
      // Keep drawing briefly while the browser reallocates/composites the canvas.
      resizeUntil = performance.now() + 250;
      renderer.domElement.dataset.settled = 'false';
      renderer.setSize(viewWidth, viewHeight); camera.aspect = viewWidth / viewHeight; camera.updateProjectionMatrix();
      // The board is laid out for the part of the picture left free by the controls.
      const free = camera.aspect / (1 - topReserve());
      if (Math.abs(free - layout.aspect) > layout.aspect * .1) layBoard(free);
      fit(true);
    };
    const observer = new ResizeObserver(resize); observer.observe(container); resize();
    const raycaster = new THREE.Raycaster(), pointer = new THREE.Vector2();
    function pick(event: PointerEvent) {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.set((event.clientX - rect.left) / rect.width * 2 - 1, -(event.clientY - rect.top) / rect.height * 2 + 1);
      raycaster.setFromCamera(pointer, camera);
      const hit = raycaster.intersectObjects(pieces.filter(p => p.node.visible).map(p => p.node), true)[0];
      return hit ? objectMap.get(hit.object.userData.pieceId) : undefined;
    }
    const activePointers = new Set<number>();
    let tap: { id: number; x: number; y: number; time: number; moved: boolean } | null = null;
    const down = (e: PointerEvent) => {
      activePointers.add(e.pointerId); cameraMoving = false;
      tap = activePointers.size === 1 ? { id: e.pointerId, x: e.clientX, y: e.clientY, time: performance.now(), moved: false } : null;
      invalidate();
    };
    const move = (e: PointerEvent) => {
      if (tap && Math.hypot(e.clientX - tap.x, e.clientY - tap.y) > (e.pointerType === 'touch' ? 10 : 5)) tap.moved = true;
      if (activePointers.size || e.pointerType === 'touch' || performance.now() - lastHover < 90 || !loaded) return;
      lastHover = performance.now();
      const id = pick(e)?.data.id || '';
      if (id !== hoverId) { hoverId = id; renderer.domElement.style.cursor = id ? 'pointer' : 'grab'; apply(); }
    };
    const upEvent = (e: PointerEvent) => {
      const isTap = tap && tap.id === e.pointerId && !tap.moved && performance.now() - tap.time < 600 && activePointers.size === 1;
      activePointers.delete(e.pointerId); tap = null;
      if (isTap && loaded) {
        const part = pick(e);
        if (part) current.current.onSelect(part.data.group, part.data.id);
      }
      invalidate();
    };
    const cancel = (e: PointerEvent) => { activePointers.delete(e.pointerId); tap = null; };
    const leave = () => { if (hoverId) { hoverId = ''; apply(); } };
    const wheel = () => { cameraMoving = false; invalidate(); };
    const lost = (e: Event) => { e.preventDefault(); setError(translate(current.current.locale, 'The graphics connection was interrupted. Reload the page.', 'A conexão com a placa gráfica foi interrompida. Recarregue a página.')); };
    const visibility = () => { if (document.hidden) { cancelAnimationFrame(raf); raf = 0; } else invalidate(); };
    const canvas = renderer.domElement;
    // Checks and captures place the camera exactly:
    // canvas.dispatchEvent(new CustomEvent('fusquinha:view', { detail: { position: [x, y, z], target: [x, y, z] } }))
    const placeCamera = (event: Event) => {
      const view = (event as CustomEvent<{ position?: number[]; target?: number[] }>).detail;
      if (view?.position?.length !== 3 || view.target?.length !== 3 || ![...view.position, ...view.target].every(Number.isFinite)) return;
      cameraMoving = false; camera.position.fromArray(view.position); controls.target.fromArray(view.target); controls.update(); invalidate();
    };
    canvas.addEventListener('fusquinha:view', placeCamera);
    canvas.addEventListener('pointerdown', down);
    canvas.addEventListener('pointermove', move);
    canvas.addEventListener('pointerup', upEvent);
    canvas.addEventListener('pointercancel', cancel);
    canvas.addEventListener('pointerleave', leave);
    canvas.addEventListener('wheel', wheel, { passive: true });
    canvas.addEventListener('webglcontextlost', lost);
    document.addEventListener('visibilitychange', visibility);
    reduced.addEventListener('change', apply);
    controls.addEventListener('change', invalidate);

    function frame(now: number) {
      raf = 0;
      if (disposed || document.hidden) return;
      if (now - lastFrame < 30) { invalidate(); return; }
      const dt = Math.min(.1, (now - lastFrame) / 1000 || .033); lastFrame = now;
      const p = current.current;
      const easing = reduced.matches ? 1 : 1 - Math.exp(-dt * 7);
      progress = THREE.MathUtils.lerp(progress, targetProgress, easing);
      if (Math.abs(progress - targetProgress) < .0001) progress = targetProgress;
      const first = THREE.MathUtils.smoothstep(progress, 0, .45);
      const all = THREE.MathUtils.smoothstep(progress, .45, 1);
      frameShadow(first);
      const vibrating = p.engineOn && !reduced.matches && all < 1;
      const motion = engineMotion(now / 1000, vibrating, 1 - all);
      model.position.set(motion.x, motion.y, motion.z);
      model.rotation.set(motion.pitch, 0, motion.roll);
      for (const part of pieces) {
        part.node.position.copy(part.home).addScaledVector(part.burst, first * (1 - all)).addScaledVector(part.offset, all);
        part.node.quaternion.copy(part.homeQuaternion);
      }
      // While the engine runs its pulleys and fan turn; stopped, they rest in the catalog pose.
      crank = vibrating ? (crank + dt * Math.PI * 2 * IDLE_TURNS) % CRANK_CYCLE : 0;
      const rigState = vehicleRig?.update(p.vehicleSwitches, dt, !p.isolated && progress === 0, reduced.matches, { hazards: p.audioClock('hazards'), wipers: p.audioClock('wipers') }, crank);
      // The maneuver rolls the whole car; its wheels turn by travel / rolling radius, so they do not slip.
      model.position.z += rigState?.travel ?? 0;
      platform.visible = !p.isolated && progress < .68;
      contactShadow.mesh.visible = !p.isolated && progress < .3;
      floor.visible = progress < .55 && !p.isolated;
      key.castShadow = progress < .55 && !p.isolated;
      const nextContactState = `${progress}:${rigState?.doorAngle.toFixed(3) ?? 0}:${rigState?.travel.toFixed(3) ?? 0}`;
      if (loaded && contactShadow.mesh.visible && nextContactState !== contactState && now - lastContactShadow > 140) {
        contactShadow.capture(); contactState = nextContactState; lastContactShadow = now;
        canvas.dataset.contactShadows = String(++contactCaptures);
      }
      if (cameraMoving) {
        camera.position.lerp(desiredPosition, easing); controls.target.lerp(desiredTarget, easing);
        if (camera.position.distanceToSquared(desiredPosition) < .00001 && controls.target.distanceToSquared(desiredTarget) < .00001) cameraMoving = false;
      }
      const controlsMoved = controls.update();
      if (now - lastShadow > 140 && (now < transition || progress !== targetProgress || rigState?.transitioning)) { renderer.shadowMap.needsUpdate = true; lastShadow = now; }
      // While the car rolls or steers its shadows follow it frame by frame.
      const pose = `${rigState?.travel ?? 0}:${rigState?.steer ?? 0}`;
      if (pose !== shadowPose) { shadowPose = pose; renderer.shadowMap.needsUpdate = true; }
      if (now - time > 80) {
        time = now;
        const shown = p.labels && !p.isolated && progress < .65;
        const placed: { button: HTMLButtonElement; x: number; y: number; w: number; h: number }[] = [];
        for (const item of labels) {
          const part = objectMap.get(item.anchor);
          item.button.hidden = !shown || !part || !part.node.visible;
          if (item.button.hidden || !part) continue;
          projection.copy(part.node.position).add(item.middle).add(model.position).project(camera);
          if (projection.z > 1 || Math.abs(projection.x) > .95 || Math.abs(projection.y) > .95) { item.button.hidden = true; continue; }
          placed.push({ button: item.button, x: (projection.x * .5 + .5) * viewWidth, y: (-projection.y * .5 + .5) * viewHeight, w: item.button.offsetWidth, h: item.button.offsetHeight });
        }
        // Labels of neighbouring groups never sit on top of each other.
        for (const label of spreadLabels(placed, viewWidth, viewHeight)) { label.button.style.left = `${label.x}px`; label.button.style.top = `${label.y}px`; }
      }
      canvas.dataset.explosion = progress.toFixed(3);
      canvas.dataset.visiblePieces = String(pieces.filter(o => o.node.visible).length);
      canvas.dataset.cameraDistance = camera.position.distanceTo(controls.target).toFixed(4);
      canvas.dataset.frames = String(++frames);
      canvas.dataset.autoRotate = String(controls.autoRotate);
      canvas.dataset.engineVibrating = String(vibrating);
      canvas.dataset.engineMotion = `${motion.x},${motion.y},${motion.z}`;
      canvas.dataset.engineCrank = crank.toFixed(3);
      canvas.dataset.headlights = String(rigState?.headlightsOn ?? false);
      canvas.dataset.doorAngle = (rigState?.doorAngle ?? 0).toFixed(4);
      canvas.dataset.wiperAngle = (rigState?.wiperAngle ?? 0).toFixed(4);
      canvas.dataset.steer = (rigState?.steer ?? 0).toFixed(4);
      canvas.dataset.travel = (rigState?.travel ?? 0).toFixed(4);
      canvas.dataset.hazardPulse = String(rigState?.pulse ?? false);
      canvas.dataset.settled = String(progress === targetProgress && !cameraMoving && !rigState?.transitioning && now >= resizeUntil);
      renderer.render(scene, camera);
      if (vibrating || rigState?.animate || rigState?.transitioning || controlsMoved || cameraMoving || controls.autoRotate || progress !== targetProgress || now < transition || now < resizeUntil || (contactShadow.mesh.visible && contactState !== nextContactState)) invalidate();
    }

    actions.current = {
      update: apply,
      reset: () => fit(),
      zoom: factor => {
        cameraMoving = false;
        const distance = camera.position.distanceTo(controls.target);
        camera.position.sub(controls.target).multiplyScalar(THREE.MathUtils.clamp(distance * factor, controls.minDistance, controls.maxDistance) / distance).add(controls.target);
        controls.update(); invalidate();
      },
      capture: () => {
        renderer.render(scene, camera);
        const picture = document.createElement('canvas'); picture.width = canvas.width; picture.height = canvas.height;
        const context = picture.getContext('2d')!;
        context.fillStyle = '#ecebdc'; context.fillRect(0, 0, picture.width, picture.height); context.drawImage(canvas, 0, 0);
        picture.toBlob(blob => {
          if (!blob) return;
          const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = 'fusquinha-amarelinho.png'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
        }, 'image/png');
      },
    };
    return () => {
      disposed = true; actions.current = null; cancelAnimationFrame(raf); observer.disconnect(); controls.dispose();
      document.removeEventListener('visibilitychange', visibility);
      reduced.removeEventListener('change', apply);
      canvas.removeEventListener('pointerdown', down); canvas.removeEventListener('pointermove', move);
      canvas.removeEventListener('pointerup', upEvent); canvas.removeEventListener('pointercancel', cancel);
      canvas.removeEventListener('pointerleave', leave); canvas.removeEventListener('wheel', wheel);
      canvas.removeEventListener('webglcontextlost', lost); canvas.removeEventListener('fusquinha:view', placeCamera);
      labels.forEach(l => l.button.remove()); vehicleRig?.dispose(); contactShadow.dispose(); disposeObject(scene); plateTexture.dispose(); replacedPlateMaps.forEach(texture => texture.dispose()); room.dispose(); environment.dispose(); studioEnvironment?.dispose(); pmrem.dispose(); renderer.dispose(); canvas.remove();
    };
  }, [props.manifest]);

  return <div className="scene">
    <div className="scene-canvas" ref={host} />
    {Boolean(status || error) && <div className={`scene-status ${error ? 'is-error' : ''}`} role={error ? 'alert' : 'status'}>
      {!error && <span className="loading-wheel" />}<p>{error || status}</p>
      {error && <button onClick={() => window.location.reload()}>{translate(props.locale, 'Try again', 'Tentar novamente')}</button>}
    </div>}
  </div>;
});

function createPlateTexture() {
  const canvas = document.createElement('canvas'); canvas.width = 960; canvas.height = 320;
  const context = canvas.getContext('2d')!;
  context.fillStyle = '#e7e5da'; context.fillRect(0, 0, 960, 320);
  context.strokeStyle = '#77796b'; context.lineWidth = 8; context.strokeRect(13, 13, 934, 294);
  context.fillStyle = '#363d33'; context.textAlign = 'center'; context.textBaseline = 'middle';
  context.font = '600 43px Arial'; context.fillText(plateLocation, 480, 64);
  context.font = '700 164px monospace'; context.fillText('FUS-1965', 480, 195);
  for (const x of [40, 920]) { context.beginPath(); context.arc(x, 40, 7, 0, Math.PI * 2); context.fill(); }
  const texture = new THREE.CanvasTexture(canvas); texture.colorSpace = THREE.SRGBColorSpace;
  texture.flipY = false; texture.name = plateLocation;
  return texture;
}

/** What the car mirrors: the softboxes of the studio overhead and, around and under it, the limewashed walls and
 * the stone floor of the garage on the page. In the bare studio the chrome would mirror a dark room. */
function garageEnvironment(studio: THREE.Texture) {
  const room = new THREE.Scene();
  const plain = (color: string, strength: number, side: THREE.Side = THREE.FrontSide) => {
    const material = new THREE.MeshBasicMaterial({ color, side, toneMapped: false });
    material.color.multiplyScalar(strength);
    return material;
  };
  const lights = new THREE.Mesh(new THREE.SphereGeometry(60, 48, 24).scale(-1, 1, 1), new THREE.MeshBasicMaterial({ map: studio, toneMapped: false }));
  lights.material.color.setScalar(GARAGE_LIGHT.studio);
  const floor = new THREE.Mesh(new THREE.CircleGeometry(40, 48), plain('#d8d2bb', GARAGE_LIGHT.floor));
  floor.rotation.x = -Math.PI / 2; floor.position.y = -1;
  const walls = new THREE.Mesh(new THREE.CylinderGeometry(16, 16, 6, 48, 1, true), plain('#efe8d4', GARAGE_LIGHT.walls, THREE.BackSide));
  walls.position.y = 2;
  // The tile frieze of the wall: on chrome it becomes the darker line that tells a mirror from white paint.
  const frieze = new THREE.Mesh(new THREE.CylinderGeometry(15.9, 15.9, 1.5, 48, 1, true), plain('#7f9f7c', GARAGE_LIGHT.frieze, THREE.BackSide));
  frieze.position.y = .35;
  room.add(lights, floor, walls, frieze);
  return room;
}
// Brightness of the things in the mirror image, tuned by eye on the yellow paint and on the bumpers.
const GARAGE_LIGHT = { studio: 1, floor: 1.4, walls: 1.8, frieze: .55 };

/** Glass and clear lamp lenses: blended, drawn last, no shadow. */
function isClear(material: THREE.Material) { return material.name === 'glass' || material.name === 'lens_clear'; }

// How strongly each palette material mirrors the studio (materials of model/fusca/materials.py, by name).
const reflections: Record<string, number> = {
  paint: .8, paint_matte: .5, wheel_white: .8, black_gloss: 1, black_satin: .6, black_matte: .4, grey_primer: .5,
  chrome: 1, aluminium: 1, reflector: 1, mirror_glass: 1, steel: .9, steel_dark: .8, zinc: .9, brass: 1, copper: 1, exhaust: .75, alu_cast: .8, lead: .7, ceramic: .7,
  rubber: .55, rubber_seal: .5, whitewall: .5, plastic_black: .7, plastic_red: .7, ivory: .8,
  lens_red: 1, lens_amber: 1, lens_white: .9, bulb: .6,
  vinyl_black: .6, vinyl_ivory: .5, carpet: .3, gauge: .5, gauge_grey: .5, plate: .5, cable_red: .5, battery: .6,
};

// Below this roughness the studio map is read at its raw texels, and flat panels magnify them into ripples.
const SHARPEST = .08;

/** Tune a palette material for the real-time studio. The GLB carries plain PBR values; the look is decided here. */
function tuneMaterial(material: THREE.MeshStandardMaterial) {
  const physical = material as THREE.MeshPhysicalMaterial;
  material.envMapIntensity = reflections[material.name] ?? .8;
  switch (material.name) {
    case 'paint':
      // Solid enamel under a clear coat: the colour comes from a soft base with little shine of its own,
      // and the crisp reflections of the studio come from the coat on top.
      material.roughness = .55; material.metalness = 0;
      if (physical.isMeshPhysicalMaterial) { physical.specularIntensity = .3; physical.clearcoat = 1; physical.clearcoatRoughness = .09; }
      break;
    case 'chrome': case 'mirror_glass': material.metalness = 1; material.roughness = SHARPEST; break;
    case 'aluminium': material.metalness = 1; material.roughness = .18; break;
    case 'reflector': material.metalness = 1; material.roughness = .12; break;
    case 'glass': case 'lens_clear': {
      // Cheap real glass: no transmission pass. A dark tint at low opacity lets the cabin show through, and the
      // reflections are boosted by 1 / opacity so they stay as bright as on solid glass.
      const lens = material.name === 'lens_clear', opacity = lens ? .22 : .2;
      if (physical.isMeshPhysicalMaterial) { physical.transmission = 0; physical.thickness = 0; physical.clearcoat = 0; }
      material.transparent = true; material.opacity = opacity; material.depthWrite = false;
      // A pane shows its outer skin only; a lamp lens shows both, so the prisms moulded on its inside can be seen.
      material.side = lens ? THREE.DoubleSide : THREE.FrontSide;
      material.color.set(lens ? '#dfe6e4' : '#16231f'); material.roughness = SHARPEST; material.metalness = 0;
      material.envMapIntensity = (lens ? .6 : 1) / opacity;
      material.userData.glow = 1 / opacity;
      break;
    }
    case 'rubber': case 'rubber_seal': case 'carpet': material.roughness = Math.max(material.roughness, .7); break;
  }
  material.roughness = Math.max(material.roughness, SHARPEST);
  if (physical.isMeshPhysicalMaterial && physical.clearcoat > 0) physical.clearcoatRoughness = Math.max(physical.clearcoatRoughness, SHARPEST);
}

function disposeObject(root: THREE.Object3D) {
  const materials = new Set<THREE.Material>(); const textures = new Set<THREE.Texture>();
  root.traverse(object => {
    if (!(object instanceof THREE.Mesh)) return;
    object.geometry.dispose();
    (Array.isArray(object.material) ? object.material : [object.material]).forEach(m => materials.add(m));
  });
  for (const material of materials) {
    Object.values(material).forEach(value => { if (value instanceof THREE.Texture) textures.add(value); }); material.dispose();
  }
  textures.forEach(t => t.dispose());
}

export default VehicleScene;
