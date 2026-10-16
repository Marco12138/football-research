import * as THREE from '../vendor/three/0.180.0/three.module.js';
import {runningPose} from './player-presentation-core.mjs';

/** A small, original skinned sports avatar. No scanned identity or measured joint pose. */
export function createPlayer(color, number) {
  const root = new THREE.Group(), body = new THREE.Group(); root.add(body);
  const bones = [], joints = {};
  function bone(name, parent, x, y, z = 0) {
    const b = new THREE.Bone(); b.name = name; b.position.set(x, y, z);
    (parent || body).add(b); joints[name] = b; bones.push(b); return b;
  }
  const pelvis = bone('pelvis', null, 0, .94), chest = bone('chest', pelvis, 0, .32);
  const head = bone('head', chest, 0, .29);
  for (const [side, sign] of [['left', -1], ['right', 1]]) {
    const hip = bone(side + 'Hip', pelvis, sign * .105, 0);
    const knee = bone(side + 'Knee', hip, 0, -.43); bone(side + 'Ankle', knee, 0, -.43);
    const shoulder = bone(side + 'Shoulder', chest, sign * .20, .16);
    const elbow = bone(side + 'Elbow', shoulder, 0, -.28); bone(side + 'Wrist', elbow, 0, -.255);
  }
  const positions = [], indices = [], colors = [], skinIndices = [], skinWeights = [];
  const team = new THREE.Color(color), skin = new THREE.Color(0xc59777), dark = new THREE.Color(0x17232a);
  const white = new THREE.Color(0xf1f0e8), hair = new THREE.Color(0x29231f);
  const boneIndex = b => bones.indexOf(b);
  function append(geometry, tint, weight, transform = new THREE.Matrix4()) {
    geometry.applyMatrix4(transform); const offset = positions.length / 3, pos = geometry.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i), c = typeof tint === 'function' ? tint(y) : tint;
      const [a, b = a, w = 1] = weight(x, y, z);
      positions.push(x, y, z); colors.push(c.r, c.g, c.b);
      skinIndices.push(boneIndex(a), boneIndex(b), 0, 0); skinWeights.push(w, 1 - w, 0, 0);
    }
    const index = geometry.index;
    for (let i = 0; i < (index ? index.count : pos.count); i++) indices.push(offset + (index ? index.getX(i) : i));
    geometry.dispose();
  }
  const blend = (upper, lower, y, joint, width = .12) => [upper, lower, THREE.MathUtils.clamp((y - joint) / width + .5, 0, 1)];
  function tube(x, rings, tint, weight) {
    const p = [], ix = [], sides = 20;
    rings.forEach(([y, rx, rz, z = 0]) => {
      for (let i = 0; i <= sides; i++) {const a = i * Math.PI * 2 / sides; p.push(x + rx * Math.cos(a), y, z + rz * Math.sin(a));}
    });
    for (let j = 0; j < rings.length - 1; j++) for (let i = 0; i < sides; i++) {
      const a = j * (sides + 1) + i, b = a + sides + 1;
      if(rings[1][0]>rings[0][0])ix.push(a,b,a+1,b,b+1,a+1);else ix.push(a,a+1,b,b,a+1,b+1);
    }
    const geometry = new THREE.BufferGeometry(); geometry.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); geometry.setIndex(ix);
    append(geometry, tint, weight);
  }
  function ellipsoid(x, y, z, rx, ry, rz, tint, b) {
    const matrix = new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion(), new THREE.Vector3(rx, ry, rz));
    append(new THREE.SphereGeometry(1, 20, 14), tint, () => [b], matrix);
  }
  tube(0, [[.90,.15,.10],[.97,.17,.115],[1.08,.16,.105],[1.22,.18,.12],[1.36,.20,.12],[1.43,.21,.10],[1.48,.16,.085],[1.51,.075,.065]], team,
    (_, y) => blend(chest, pelvis, y, 1.16, .30));
  ellipsoid(0, .94, 0, .17, .14, .115, dark, pelvis);
  tube(0, [[1.49,.063,.060],[1.57,.060,.057]], skin, () => [head]);
  ellipsoid(0,1.665,.003,.116,.153,.120,skin,head);
  const cap = new THREE.SphereGeometry(1,20,12,0,Math.PI*2,0,1.35);
  append(cap,hair,()=>[head],new THREE.Matrix4().compose(new THREE.Vector3(0,1.686,-.007),new THREE.Quaternion(),new THREE.Vector3(.119,.142,.123)));
  ellipsoid(0,1.657,.121,.021,.031,.030,skin,head);
  for(const side of [-1,1]) {
    ellipsoid(side*.116,1.66,.005,.019,.033,.022,skin,head);
    ellipsoid(side*.043,1.691,.112,.009,.006,.006,dark,head);
  }
  for (const [side, sign] of [['left', -1], ['right', 1]]) {
    const hip=joints[side+'Hip'], knee=joints[side+'Knee'], ankle=joints[side+'Ankle'];
    tube(sign*.105, [[.965,.105,.10],[.87,.105,.105],[.76,.095,.098],[.735,.093,.095]],dark,()=>[hip]);
    tube(sign*.105, [[.74,.085,.083],[.64,.075,.076],[.56,.063,.065],[.51,.057,.061],[.46,.059,.064],[.36,.065,.067],[.23,.047,.048],[.08,.035,.042]],
      y=>y<.39?team:skin,(_,y)=>y>.25?blend(hip,knee,y,.51):blend(knee,ankle,y,.10,.10));
    tube(sign*.105,[[.39,.063,.066],[.375,.064,.067]],white,()=>[knee]);
    ellipsoid(sign*.105,.068,.055,.056,.048,.126,dark,ankle);
    ellipsoid(sign*.105,.038,.059,.057,.016,.126,white,ankle);
    const shoulder=joints[side+'Shoulder'], elbow=joints[side+'Elbow'], wrist=joints[side+'Wrist'];
    ellipsoid(sign*.20,1.42,0,.068,.085,.073,team,shoulder);
    tube(sign*.20,[[1.44,.066,.072],[1.35,.064,.070],[1.27,.059,.063],[1.25,.058,.062]],team,()=>[shoulder]);
    tube(sign*.20,[[1.25,.052,.057],[1.19,.048,.051],[1.14,.044,.048],[1.10,.042,.046],[1.05,.045,.049],[.96,.037,.042],[.885,.029,.035]],skin,
      (_,y)=>blend(shoulder,elbow,y,1.14,.10));
    ellipsoid(sign*.20,.845,.004,.034,.058,.035,skin,wrist);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));
  geometry.setAttribute('color',new THREE.Float32BufferAttribute(colors,3));
  geometry.setAttribute('skinIndex',new THREE.Uint16BufferAttribute(skinIndices,4));
  geometry.setAttribute('skinWeight',new THREE.Float32BufferAttribute(skinWeights,4));
  geometry.setIndex(indices); geometry.computeVertexNormals();
  const material=new THREE.MeshStandardMaterial({vertexColors:true,roughness:.88,metalness:0});
  const mesh=new THREE.SkinnedMesh(geometry,material); body.add(mesh); body.updateMatrixWorld(true);
  mesh.bind(new THREE.Skeleton(bones)); mesh.castShadow=true; mesh.receiveShadow=true; mesh.frustumCulled=false;
  const materials=[material];
  if(number!==null&&number!==undefined&&String(number)!=='') {
    const canvas=document.createElement('canvas');canvas.width=128;canvas.height=160;
    const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.font='bold 112px Arial';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(String(number),64,85,118);
    const texture=new THREE.CanvasTexture(canvas);texture.colorSpace=THREE.SRGBColorSpace;
    for(const sign of [-1,1]) {
      const m=new THREE.MeshStandardMaterial({map:texture,transparent:true,roughness:.9,depthWrite:false});
      const patch=new THREE.Mesh(new THREE.PlaneGeometry(.16,.20),m);patch.position.set(0,.045,sign*.124);if(sign<0)patch.rotation.y=Math.PI;chest.add(patch);materials.push(m);
    }
  }
  const marker=new THREE.Mesh(new THREE.RingGeometry(.28,.31,40),new THREE.MeshBasicMaterial({color,side:THREE.DoubleSide,transparent:true,opacity:.65}));marker.rotation.x=-Math.PI/2;marker.position.y=.012;root.add(marker);
  const contact=new THREE.Mesh(new THREE.PlaneGeometry(.72,.60),new THREE.MeshBasicMaterial({map:contactTexture(),transparent:true,opacity:.30,depthWrite:false}));contact.rotation.x=-Math.PI/2;contact.position.y=.008;root.add(contact);
  return {root,body,joints,mesh,materials,head,marker,contact,numberMaterials:materials.slice(1)};
}

/** Set cosmetic joints only; the caller retains sole control of the tracked root. */
export function posePlayer(player,speed,distance,continuous,reconstructed) {
  const pose=runningPose(speed,distance,continuous),j=player.joints;
  j.pelvis.position.y=.94+pose.bounce;j.chest.rotation.x=pose.lean;
  ['left','right'].forEach((side,index)=>{
    j[side+'Hip'].rotation.x=pose.legs[index].hip;j[side+'Knee'].rotation.x=pose.legs[index].knee;j[side+'Ankle'].rotation.x=pose.legs[index].ankle;
    j[side+'Shoulder'].rotation.x=pose.arms[index].shoulder;j[side+'Shoulder'].rotation.z=index?-.08:.08;
    j[side+'Elbow'].rotation.x=pose.arms[index].elbow;
  });
  player.mesh.material.transparent=reconstructed;player.mesh.material.opacity=reconstructed?.42:1;
  player.mesh.material.wireframe=reconstructed;player.mesh.castShadow=!reconstructed;
  player.numberMaterials.forEach(m=>m.opacity=reconstructed?.45:1);player.contact.material.opacity=reconstructed?.10:.30;
  player.mesh.userData.pose=pose;
}

let contactMap;
/** Release scene-specific GPU resources between cases, retaining one shared contact texture. */
export function disposePresentation(scene){
  if(!scene)return;const resources=new Set();
  scene.traverse(o=>{if(o.geometry)resources.add(o.geometry);if(o.skeleton)resources.add(o.skeleton);
    for(const m of Array.isArray(o.material)?o.material:o.material?[o.material]:[]){resources.add(m);for(const v of Object.values(m))if(v?.isTexture&&v!==contactMap)resources.add(v);}
    if(o.shadow?.map)resources.add(o.shadow.map);
  });resources.forEach(r=>r.dispose());
}
function contactTexture(){
  if(contactMap)return contactMap;
  const c=document.createElement('canvas');c.width=c.height=64;const x=c.getContext('2d');
  const g=x.createRadialGradient(32,32,2,32,32,31);g.addColorStop(0,'rgba(15,24,18,.8)');g.addColorStop(1,'rgba(15,24,18,0)');x.fillStyle=g;x.fillRect(0,0,64,64);
  contactMap=new THREE.CanvasTexture(c);return contactMap;
}

/** Native ball center is independent of this texture and its ground marker. */
export function createBall(){
  const root=new THREE.Group(),sphere=new THREE.Group();
  const shell=new THREE.Mesh(new THREE.SphereGeometry(.115,32,20),new THREE.MeshStandardMaterial({color:0xf7f6ec,roughness:.65}));shell.castShadow=true;sphere.add(shell);
  const layout=new THREE.IcosahedronGeometry(1,0),vertices=layout.attributes.position,seen=new Set();
  for(let i=0;i<vertices.count;i++){
    const normal=new THREE.Vector3().fromBufferAttribute(vertices,i).normalize(),key=normal.toArray().map(n=>n.toFixed(4)).join(',');if(seen.has(key))continue;seen.add(key);
    const rotation=new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0,0,1),normal),points=[],normals=[],steps=6;
    for(let j=0;j<5;j++){
      const a=j*Math.PI*2/5,b=(j+1)*Math.PI*2/5;
      const vertex=(u,v)=>new THREE.Vector3(.038*(u*Math.cos(a)+v*Math.cos(b))/steps,.038*(u*Math.sin(a)+v*Math.sin(b))/steps,.115).applyQuaternion(rotation).normalize();
      const triangle=(...vs)=>vs.forEach(v=>{normals.push(...v.toArray());points.push(...v.multiplyScalar(.1158).toArray());});
      for(let u=0;u<steps;u++)for(let v=0;v<steps-u;v++){
        triangle(vertex(u,v),vertex(u+1,v),vertex(u,v+1));
        if(u+v<steps-1)triangle(vertex(u+1,v),vertex(u+1,v+1),vertex(u,v+1));
      }
    }
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(points,3));geometry.setAttribute('normal',new THREE.Float32BufferAttribute(normals,3));
    sphere.add(new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({color:0x16202a,roughness:.7})));
  }
  layout.dispose();
  const ring=new THREE.Mesh(new THREE.RingGeometry(.18,.22,40),new THREE.MeshBasicMaterial({color:0xf1c655,side:THREE.DoubleSide,transparent:true,opacity:.8}));ring.rotation.x=-Math.PI/2;
  root.add(sphere,ring);return {root,sphere,ring};
}

/** Deterministic, local bitmap turf. No external textures or invented stadium identity. */
export function turfTexture(){
  const c=document.createElement('canvas');c.width=c.height=512;const x=c.getContext('2d');
  const pixels=x.createImageData(512,512);let seed=74931;
  for(let i=0;i<pixels.data.length;i+=4){seed=(Math.imul(seed,1664525)+1013904223)>>>0;const n=(seed>>>24)/255;pixels.data[i]=82+n*30;pixels.data[i+1]=117+n*32;pixels.data[i+2]=61+n*22;pixels.data[i+3]=255;}
  x.putImageData(pixels,0,0);const map=new THREE.CanvasTexture(c);map.colorSpace=THREE.SRGBColorSpace;map.wrapS=map.wrapT=THREE.RepeatWrapping;map.repeat.set(42,30);map.anisotropy=4;return map;
}

/** Rebuild the physical-sized field; environment is presentation, not venue reconstruction. */
export function createPitch(scene,pitch){
  const L=pitch.length,W=pitch.width,white=0xf6f5e9;
  scene.background=new THREE.Color(0xd6e7ed);scene.fog=new THREE.Fog(0xd6e7ed,100,230);
  scene.add(new THREE.HemisphereLight(0xe8f5ff,0x485b31,2.1));
  const sun=new THREE.DirectionalLight(0xfff4dd,2.7);sun.position.set(-35,65,-20);sun.castShadow=true;
  sun.shadow.mapSize.set(innerWidth<600?1024:2048,innerWidth<600?1024:2048);
  Object.assign(sun.shadow.camera,{left:-L*.7,right:L*.7,top:W*.9,bottom:-W*.9,near:1,far:160});sun.shadow.bias=-.00015;sun.shadow.normalBias=.025;scene.add(sun);
  const turf=turfTexture();
  const ground=new THREE.Mesh(new THREE.PlaneGeometry(L+120,W+110),new THREE.MeshStandardMaterial({color:0xa0b58c,map:turf,roughness:1}));ground.rotation.x=-Math.PI/2;ground.position.y=-.012;ground.receiveShadow=true;scene.add(ground);
  for(let i=0;i<12;i++){
    const stripe=new THREE.Mesh(new THREE.PlaneGeometry(L/12,W),new THREE.MeshStandardMaterial({color:i%2?0xb1c5a5:0x97b18c,map:turf,roughness:1}));stripe.rotation.x=-Math.PI/2;stripe.position.set(-L/2+(i+.5)*L/12,0,0);stripe.receiveShadow=true;scene.add(stripe);
  }
  const lineMaterial=new THREE.MeshStandardMaterial({color:white,roughness:1}),markVertices=[],markIndices=[];
  function marking(points,width=.12){
    for(let i=1;i<points.length;i++){const [a,b]=[points[i-1],points[i]],dx=b[0]-a[0],dz=b[1]-a[1];
      const length=Math.hypot(dx,dz);if(!length)continue;const ox=-dz/length*width/2,oz=dx/length*width/2,n=markVertices.length/3;
      markVertices.push(a[0]+ox,.014,a[1]+oz,b[0]+ox,.014,b[1]+oz,b[0]-ox,.014,b[1]-oz,a[0]-ox,.014,a[1]-oz);markIndices.push(n,n+1,n+2,n,n+2,n+3);}
  }
  const arc=(x,z,r,start,end)=>Array.from({length:81},(_,i)=>{const a=start+(end-start)*i/80;return [x+r*Math.cos(a),z+r*Math.sin(a)];});
  marking([[-L/2,-W/2],[L/2,-W/2],[L/2,W/2],[-L/2,W/2],[-L/2,-W/2]]);marking([[0,-W/2],[0,W/2]]);marking(arc(0,0,9.15,0,2*Math.PI));
  function dot(x,z){const m=new THREE.Mesh(new THREE.CircleGeometry(.12,20),lineMaterial);m.rotation.x=-Math.PI/2;m.position.set(x,.016,z);scene.add(m);}dot(0,0);
  const goals=[];
  for(const sign of [-1,1]){
    for(const [depth,width] of [[16.5,40.32],[5.5,18.32]])marking([[sign*L/2,-width/2],[sign*(L/2-depth),-width/2],[sign*(L/2-depth),width/2],[sign*L/2,width/2]]);
    dot(sign*(L/2-11),0);const theta=Math.acos(5.5/9.15);
    marking(arc(sign*(L/2-11),0,9.15,sign>0?Math.PI-theta:-theta,sign>0?Math.PI+theta:theta));
    const postMaterial=new THREE.MeshStandardMaterial({color:white,roughness:.42});
    for(const z of [-3.66,3.66]){const p=new THREE.Mesh(new THREE.CylinderGeometry(.06,.06,2.44,12),postMaterial);p.position.set(sign*L/2,1.22,z);p.castShadow=true;scene.add(p);}
    const cross=new THREE.Mesh(new THREE.CylinderGeometry(.06,.06,7.32,12),postMaterial);cross.rotation.x=Math.PI/2;cross.position.set(sign*L/2,2.44,0);cross.castShadow=true;scene.add(cross);
    const net=[];const add=(a,b)=>net.push(...a,...b),front=sign*L/2,back=sign*(L/2+1.8);
    for(let z=-3.66;z<=3.67;z+=.305){add([front,2.44,z],[back,2.44,z]);add([back,0,z],[back,2.44,z]);}
    for(let h=0;h<=2.45;h+=.244){add([back,h,-3.66],[back,h,3.66]);for(const z of [-3.66,3.66])add([front,h,z],[back,h,z]);}
    for(let d=0;d<=1.81;d+=.3)for(const z of [-3.66,3.66])add([front+sign*d,0,z],[front+sign*d,2.44,z]);
    const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(net,3));scene.add(new THREE.LineSegments(g,new THREE.LineBasicMaterial({color:0xe4ebdf,transparent:true,opacity:.45})));
    for(const side of [-1,1]){
      const flag=new THREE.Mesh(new THREE.CylinderGeometry(.018,.018,1.5,8),postMaterial);flag.position.set(sign*L/2,.75,side*W/2);scene.add(flag);
      const cloth=new THREE.Mesh(new THREE.PlaneGeometry(.35,.25),new THREE.MeshStandardMaterial({color:0xe6be49,side:THREE.DoubleSide}));cloth.position.set(sign*L/2+.16,1.34,side*W/2);scene.add(cloth);
      const start=sign>0?(side>0?Math.PI:Math.PI/2):(side>0?-Math.PI/2:0);marking(arc(sign*L/2,side*W/2,1,start,start+Math.PI/2),.09);
    }
    goals.push({x:sign*L/2,sign});
  }
  // Low perimeter rails supply depth cues without claiming to reconstruct the real stadium.
  const railMaterial=new THREE.MeshStandardMaterial({color:0x66776e,roughness:.85});
  for(const sign of [-1,1]){
    for(let x=-L/2-7;x<=L/2+7;x+=6){const pole=new THREE.Mesh(new THREE.CylinderGeometry(.035,.035,1.1,6),railMaterial);pole.position.set(x,.55,sign*(W/2+8));scene.add(pole);}
    const rail=new THREE.Mesh(new THREE.BoxGeometry(L+14,.055,.055),railMaterial);rail.position.set(0,1.05,sign*(W/2+8));scene.add(rail);
  }
  const markings=new THREE.BufferGeometry();markings.setAttribute('position',new THREE.Float32BufferAttribute(markVertices,3));markings.setIndex(markIndices);markings.computeVertexNormals();
  const markingMesh=new THREE.Mesh(markings,lineMaterial);markingMesh.receiveShadow=true;scene.add(markingMesh);
  return goals;
}
