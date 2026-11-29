import {
  eyeState,
  subscribeEyes,
  EYE_DECLARATIONS,
  EYE_TRANSFORM,
} from "./eyes.js";
import { scenePixelRatio } from "../shared/performance.js";
import { motion, sceneFrames, authState } from "./motion.js";
import { SCENE_SETTINGS } from "../shared/config.js";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
const koiModel = new URL(
  "../../assets/models/crystal-koi-web.glb",
  import.meta.url,
);
import {
  KOI_VERTEX_DECLARATIONS,
  KOI_VERTEX_TRANSFORM,
} from "../shared/shaders/koi.js";

/** Giữ model, vật liệu và ánh sáng Homepage trong vùng bố cục đăng nhập. */
export function initKoi() {
  const root = document.documentElement;
  try {
    // Thiết lập renderer và độ sáng tổng thể của cá.
    const renderer = new THREE.WebGLRenderer({
      canvas: document.querySelector("#koi"),
      alpha: true,
      antialias: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(scenePixelRatio());
    const panel = document.querySelector(".fish-scene");
    renderer.setSize(panel.clientWidth, panel.clientHeight);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 0.82;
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
      panel.clientWidth / panel.clientHeight,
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
      eyeClosed: { value: 0 },
      swimTime: { value: 0 },
      swimAmp: { value: 0.075 },
      windTime: { value: 0 },
      windStrength: { value: 0 },
    };

    // Tải GLB, chuẩn hoá mô hình và thay vật liệu bằng chất liệu pha lê.
    new GLTFLoader().load(
      koiModel.href,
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
            shader.vertexShader =
              KOI_VERTEX_DECLARATIONS + EYE_DECLARATIONS + shader.vertexShader;
            shader.vertexShader = shader.vertexShader.replace(
              "#include <begin_vertex>",
              KOI_VERTEX_TRANSFORM + EYE_TRANSFORM,
            );
          };
          body.add(new THREE.Mesh(geometry, material));
        });
        request();
      },
      undefined,
      () => {
        root.dataset.koi = "unavailable";
      },
    );

    // Giữ dáng cá pha lê của trang chủ; không đổi tư thế theo biểu mẫu.
    let elapsed = 0;
    function draw(dt = 0) {
      elapsed += dt;
      const closing = authState.mode === "login" && eyeState.passwordFocused;
      const response =
        motion.reduced || motion.paused ? 1 : 1 - Math.exp(-dt * 16);
      uniforms.eyeClosed.value +=
        ((closing ? 1 : 0) - uniforms.eyeClosed.value) * response;
      root.dataset.fishEyes =
        uniforms.eyeClosed.value > 0.9
          ? "closed"
          : uniforms.eyeClosed.value < 0.1
            ? "open"
            : "blinking";
      const mobile = innerWidth <= 820;
      uniforms.swimTime.value = elapsed * 0.66;
      uniforms.swimAmp.value = motion.reduced ? 0 : 0.045;
      uniforms.windTime.value = elapsed;
      uniforms.windStrength.value = motion.reduced ? 0 : 1;
      const bob = motion.reduced ? 0 : Math.sin(elapsed * 0.65) * 0.008;
      rig.position.set(
        ((mobile ? 0.12 : 0.02) * fw) / 2,
        (((mobile ? 0.38 : 0.16) + bob) * fh) / 2,
        0,
      );
      rig.rotation.set(0.05, 0.18, -0.92);
      body.scale.setScalar(
        fh *
          (mobile
            ? SCENE_SETTINGS.mobileHeroFishSize
            : SCENE_SETTINGS.desktopHeroFishSize),
      );
      camera.rotation.set(0, 0, 0);
      if (!body.children.length || renderer.getContext().isContextLost())
        return;
      renderer.render(scene, camera);
      root.dataset.koi = "loaded";
      root.dataset.fishPhase = "homepage";
    }
    const request = sceneFrames(draw, { fps: innerWidth <= 820 ? 30 : 60 });
    subscribeEyes(request);
    const resize = () => {
      renderer.setSize(panel.clientWidth, panel.clientHeight);
      camera.aspect = panel.clientWidth / panel.clientHeight;
      camera.updateProjectionMatrix();
      fw = fh * camera.aspect;
      request();
    };
    window.addEventListener("resize", resize);
    if (window.ResizeObserver) new ResizeObserver(resize).observe(panel);
    renderer.domElement.addEventListener("webglcontextlost", (event) => {
      event.preventDefault();
      root.dataset.koi = "unavailable";
    });
    renderer.domElement.addEventListener("webglcontextrestored", request);
  } catch {
    root.dataset.koi = "unavailable";
  }
}
