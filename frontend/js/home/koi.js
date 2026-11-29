import { scenePixelRatio, fishFrameInterval } from "../shared/performance.js";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { pointer, reduced } from "./state.js";
import { ASSETS, SCENE_SETTINGS } from "../shared/config.js";
import {
  KOI_VERTEX_DECLARATIONS,
  KOI_VERTEX_TRANSFORM,
} from "../shared/shaders/koi.js";

/** Cảnh 3D: ánh sáng → camera → cá → chuyển động theo cuộn. */
export function initKoi() {
  try {
    // Thiết lập renderer và độ sáng tổng thể của cá.
    const renderer = new THREE.WebGLRenderer({
      canvas: document.querySelector("#koi"),
      alpha: true,
      antialias: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(scenePixelRatio());
    renderer.setSize(innerWidth, innerHeight);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = SCENE_SETTINGS.fishExposure;
    const scene = new THREE.Scene(),
      pmrem = new THREE.PMREMGenerator(renderer),
      room = new RoomEnvironment();
    scene.environment = pmrem.fromScene(room, 0.04).texture;
    room.dispose();
    pmrem.dispose();
    scene.add(new THREE.HemisphereLight(0xb3d1ff, 0x163c80, 0.7));
    let key = new THREE.DirectionalLight(0xd0e5ff, 1.6);
    key.position.set(3, 5, 6);
    scene.add(key);
    let rim = new THREE.DirectionalLight(0x5a97ff, 2.8);
    rim.position.set(-5, -1, -4);
    scene.add(rim);

    // Camera phối cảnh và kích thước khung nhìn tại z = 0.
    const camera = new THREE.PerspectiveCamera(
      30,
      innerWidth / innerHeight,
      0.1,
      100,
    );
    camera.position.z = 10;
    const rig = new THREE.Group(),
      body = new THREE.Group();
    rig.add(body);
    scene.add(rig);
    let fh = 2 * Math.tan(Math.PI / 12) * 10,
      fw = fh * camera.aspect;

    const uniforms = {
      swimTime: { value: 0 },
      swimAmp: { value: 0.075 },
      windTime: { value: 0 },
      windStrength: { value: reduced ? 0 : 1 },
    };

    // Tải GLB, chuẩn hoá mô hình và thay vật liệu bằng chất liệu pha lê.
    new GLTFLoader().load(
      ASSETS.koiModel,
      (gltf) => {
        gltf.scene.updateMatrixWorld(true);
        const meshes = [];
        gltf.scene.traverse((o) => {
          if (o.isMesh) {
            const geometry = o.geometry.clone();
            geometry.applyMatrix4(o.matrixWorld);
            meshes.push({ geometry, map: o.material.map || null });
          }
        });
        const bounds = new THREE.Box3();
        meshes.forEach(({ geometry }) => {
          geometry.computeBoundingBox();
          bounds.union(geometry.boundingBox);
        });
        let size = bounds.getSize(new THREE.Vector3()),
          axis =
            size.z >= size.x && size.z >= size.y
              ? "z"
              : size.y > size.x
                ? "y"
                : "x";
        const orient = new THREE.Matrix4();
        if (axis === "z") orient.makeRotationY(Math.PI / 2);
        else if (axis === "y") orient.makeRotationZ(-Math.PI / 2);
        const flip = new THREE.Matrix4().makeRotationY(Math.PI);
        flip.multiply(orient);
        bounds.makeEmpty();
        meshes.forEach(({ geometry }) => {
          geometry.applyMatrix4(flip);
          geometry.computeBoundingBox();
          bounds.union(geometry.boundingBox);
        });
        const center = bounds.getCenter(new THREE.Vector3());
        size = bounds.getSize(new THREE.Vector3());
        const length = Math.max(size.x, size.y, size.z);
        meshes.forEach(({ geometry, map }) => {
          geometry.translate(-center.x, -center.y, -center.z);
          geometry.scale(1 / length, 1 / length, 1 / length);
          geometry.computeVertexNormals();
          const vertices = geometry.getAttribute("position"),
            barbelWeights = new Float32Array(vertices.count);
          let movingBarbels = 0;
          for (let i = 0; i < vertices.count; i++) {
            const x = vertices.getX(i),
              y = vertices.getY(i),
              z = Math.abs(vertices.getZ(i));
            const weight =
              THREE.MathUtils.smoothstep(x, 0.35, 0.39) *
              THREE.MathUtils.smoothstep(-y, 0.082, 0.132) *
              THREE.MathUtils.smoothstep(z, 0.052, 0.108);
            barbelWeights[i] = weight;
            if (weight > 0.01) movingBarbels++;
          }
          geometry.setAttribute(
            "barbelWeight",
            new THREE.BufferAttribute(barbelWeights, 1),
          );
          document.documentElement.dataset.whiskerVertices = String(
            Number(document.documentElement.dataset.whiskerVertices || 0) +
              movingBarbels,
          );
          const material = new THREE.MeshPhysicalMaterial({
            color: map ? 0x89a9d0 : 0x7399c6,
            map,
            emissiveMap: map,
            roughness: 0.26,
            metalness: 0.15,
            clearcoat: 1,
            clearcoatRoughness: 0.1,
            iridescence: 0.6,
            iridescenceIOR: 1.4,
            iridescenceThicknessRange: [260, 700],
            emissive: 0x215ed6,
            emissiveIntensity: 0.3,
            sheen: 0.25,
            sheenColor: 0x9ad4ff,
            transparent: true,
            opacity: 0.95,
            envMapIntensity: 0.6,
            side: THREE.DoubleSide,
          });
          material.onBeforeCompile = (shader) => {
            Object.assign(shader.uniforms, uniforms);
            shader.vertexShader = KOI_VERTEX_DECLARATIONS + shader.vertexShader;
            shader.vertexShader = shader.vertexShader.replace(
              "#include <begin_vertex>",
              KOI_VERTEX_TRANSFORM,
            );
          };
          body.add(new THREE.Mesh(geometry, material));
        });
        document.documentElement.dataset.koi = "loaded";
        if (reduced) draw(performance.now());
      },
      undefined,
      () => {
        document.documentElement.dataset.koi = "unavailable";
      },
    );

    // Sáu tư thế theo cuộn. x/y: vị trí; s: kích thước; yaw/pitch/roll: góc quay.
    const base = [
        {
          x: 0.02,
          y: 0.16,
          s: SCENE_SETTINGS.desktopHeroFishSize,
          yaw: 0.18,
          pitch: -0.92,
          roll: 0.05,
        },
        { x: -0.66, y: -0.6, s: 0.42, yaw: 0.5, pitch: 0.2, roll: -0.1 },
        { x: 0.5, y: -0.5, s: 0.46, yaw: -0.35, pitch: 0.32, roll: 0.1 },
        { x: 0.4, y: -0.78, s: 0.5, yaw: 0.55, pitch: -0.05, roll: 0.08 },
        { x: -0.42, y: -0.42, s: 0.6, yaw: 3, pitch: 0.12, roll: -0.06 },
        { x: -0.7, y: 0.56, s: 0.48, yaw: 0.3, pitch: -0.14, roll: 0.05 },
      ],
      phone = [
        [0.12, 0.38, SCENE_SETTINGS.mobileHeroFishSize],
        [0.42, -0.72, 0.3],
        [-0.35, -0.74, 0.3],
        [0.38, -0.74, 0.3],
        [-0.3, -0.76, 0.32],
        [0.3, -0.74, 0.32],
      ];
    let poses = [],
      positions = [],
      current = { ...base[0] };
    const top = (id) =>
      document.querySelector(id).getBoundingClientRect().top + scrollY;
    function measure() {
      let h = innerHeight;
      poses = base.map((p, i) =>
        innerWidth <= 820
          ? { ...p, x: phone[i][0], y: phone[i][1], s: phone[i][2] }
          : { ...p },
      );
      positions = [
        0,
        top("#studio") + 0.2 * h,
        top("#dash") +
          document.querySelector("#dash").offsetHeight / 2 -
          0.5 * h,
        top("#packs") + 0.3 * h,
        top("#uses") + 0.3 * h,
        Math.min(top("#end"), document.documentElement.scrollHeight - h),
      ];
      if (reduced) draw(performance.now());
    }
    function target() {
      let y = scrollY,
        i = 0;
      while (i < positions.length - 2 && y > positions[i + 1]) i++;
      let t = THREE.MathUtils.clamp(
        (y - positions[i]) / (positions[i + 1] - positions[i]),
        0,
        1,
      );
      t = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
      let p = {};
      Object.keys(base[0]).forEach(
        (k) => (p[k] = THREE.MathUtils.lerp(poses[i][k], poses[i + 1][k], t)),
      );
      return p;
    }

    // Vòng lặp animation: tính vận tốc cuộn, uốn cá, lay râu và giữ nhịp render theo thiết bị.
    let prev = performance.now(),
      elapsed = 0,
      lastY = scrollY,
      vel = 0;
    let frame = 0;
    function draw(now) {
      frame = 0;
      if (document.hidden) {
        prev = now;
        return;
      }
      if (!reduced && now - prev < fishFrameInterval() - 1) {
        frame = requestAnimationFrame(draw);
        return;
      }
      let dt = Math.min((now - prev) / 1000, 0.05);
      prev = now;
      let instant = dt ? (scrollY - lastY) / dt : 0;
      lastY = scrollY;
      vel += (instant - vel) * 0.1;
      let speedUp = Math.min(Math.abs(vel) / 1800, 1.4);
      if (!reduced) {
        elapsed += dt;
        uniforms.swimTime.value += dt * (1 + speedUp);
        uniforms.swimAmp.value = 0.07 + 0.03 * speedUp;
      } else uniforms.swimAmp.value = 0;
      uniforms.windTime.value = elapsed;
      const p = target(),
        k = reduced ? 1 : 1 - Math.exp(-3.2 * dt);
      for (const key in p) current[key] += (p[key] - current[key]) * k;
      let bob = reduced ? 0 : Math.sin(0.9 * elapsed) * 0.018;
      rig.position.set((current.x * fw) / 2, ((current.y + bob) * fh) / 2, 0);
      rig.rotation.set(
        current.roll + (reduced ? 0 : Math.sin(0.7 * elapsed) * 0.04),
        current.yaw + (reduced ? 0 : Math.sin(0.5 * elapsed) * 0.06),
        current.pitch,
        "XYZ",
      );
      body.scale.setScalar(current.s * fh);
      const tilt = reduced ? 1 : 1 - Math.exp(-dt / 0.1);
      camera.rotation.y += (-pointer.tx * 0.01745 - camera.rotation.y) * tilt;
      camera.rotation.x += (pointer.ty * 0.01745 - camera.rotation.x) * tilt;
      if (body.children.length) renderer.render(scene, camera);
      if (!reduced) frame = requestAnimationFrame(draw);
    }
    measure();
    addEventListener("resize", () => {
      renderer.setPixelRatio(scenePixelRatio());
      renderer.setSize(innerWidth, innerHeight);
      camera.aspect = innerWidth / innerHeight;
      camera.updateProjectionMatrix();
      fw = fh * camera.aspect;
      measure();
    });
    addEventListener("load", measure);
    document.fonts.ready.then(measure);
    if (reduced)
      addEventListener("scroll", () => draw(performance.now()), {
        passive: true,
      });
    else frame = requestAnimationFrame(draw);
    document.addEventListener("visibilitychange", () => {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      prev = performance.now();
      if (!document.hidden && !reduced) frame = requestAnimationFrame(draw);
    });
  } catch {
    document.documentElement.dataset.koi = "unavailable";
  }
}
