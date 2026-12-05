import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { stripVTControlCharacters } from 'node:util';
import { inflateSync } from 'node:zlib';

const here = path.dirname(fileURLToPath(import.meta.url));
const workspace = path.resolve(here, '..', '..', '..');
const meshoptExtension = 'EXT_meshopt_compression';
const externalImage = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNYoCECAAJIAN3qAOC+AAAAAElFTkSuQmCC', 'base64');
const embeddedImage = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGPg32cDAAHpAQpL6HxuAAAAAElFTkSuQmCC', 'base64');
const riggedFixture = path.join(here, 'fixtures', 'rigged-scene.py');
const texturedFixture = path.join(here, 'fixtures', 'textured-quad.fbx');

const [converter, ...args] = process.argv.slice(2);
if (!converter || converter === '--help') {
    console.log('Usage: node verify.mjs <egp-fbx2gltf.exe> [--editor <path>] [--validator <gltf-validator package directory>] [--meshopt-decoder <path>] [--blender <path>]');
    process.exit(converter === '--help' ? 0 : 2);
}

const options = Object.create(null);
for (let i = 0; i < args.length; i += 2) {
    const key = args[i];
    assert(['--editor', '--validator', '--meshopt-decoder', '--blender'].includes(key), `Unknown option ${key}`);
    assert(args[i + 1] && !args[i + 1].startsWith('--'), `Missing path for ${key}`);
    options[key] = path.resolve(args[i + 1]);
}

const scratch = path.join(workspace, '.egp-data', 'tests', 'fbx2gltf-verify');
fs.mkdirSync(scratch, { recursive: true });
const run = fs.mkdtempSync(path.join(scratch, 'run-'));
console.log(`Verification artifacts: ${run}`);

function command(name, executable, argv, shouldSucceed = true, env = process.env) {
    const result = spawnSync(executable, argv, { encoding: 'utf8', maxBuffer: 8 * 1024 * 1024, timeout: 120_000, windowsHide: true, env });
    fs.writeFileSync(path.join(run, `${name}.log`), `${result.stdout ?? ''}\n${result.stderr ?? ''}`);
    assert.ifError(result.error);
    assert.notEqual(result.status, null, `${name} terminated by ${result.signal}`);
    assert.equal(result.status === 0, shouldSucceed, `${name} returned ${result.status}\n${result.stdout}\n${result.stderr}`);
    return result;
}

function convert(name, source, output, extra = [], shouldSucceed = true) {
    return command(name, path.resolve(converter), [source, '--out', output, ...extra], shouldSucceed);
}

function readAsset(file) {
    if (path.extname(file) === '.gltf') return { file, json: JSON.parse(fs.readFileSync(file, 'utf8')), binary: null };

    const contents = fs.readFileSync(file);
    assert.equal(contents.toString('ascii', 0, 4), 'glTF');
    assert.equal(contents.readUInt32LE(4), 2);
    assert.equal(contents.readUInt32LE(8), contents.length);
    const jsonLength = contents.readUInt32LE(12);
    assert.equal(jsonLength % 4, 0);
    assert.equal(contents.toString('ascii', 16, 20), 'JSON');
    const jsonEnd = 20 + jsonLength;
    const json = JSON.parse(contents.toString('utf8', 20, jsonEnd));
    const binaryLength = contents.readUInt32LE(jsonEnd);
    assert.equal(binaryLength % 4, 0);
    assert.equal(contents.readUInt32LE(jsonEnd + 4), 0x004e4942);
    assert.equal(jsonEnd + 8 + binaryLength, contents.length);
    return { file, json, binary: contents.subarray(jsonEnd + 8) };
}

function readUri(asset, uri) {
    const decoded = decodeURIComponent(uri);
    assert(!path.isAbsolute(decoded) && !decoded.includes('\\') && !decoded.includes(':'), `Nonportable URI ${uri}`);
    assert(!decoded.split('/').includes('..'), `URI escapes the asset directory: ${uri}`);
    return fs.readFileSync(path.join(path.dirname(asset.file), decoded));
}

function bufferBytes(asset, index) {
    const descriptor = asset.json.buffers[index];
    assert(descriptor, `Missing buffer ${index}`);
    const bytes = descriptor.uri === undefined ? asset.binary : readUri(asset, descriptor.uri);
    assert(bytes, `Missing data for buffer ${index}`);
    assert(bytes.length >= descriptor.byteLength, `Buffer ${index} exceeds its storage`);
    return bytes.subarray(0, descriptor.byteLength);
}

function checkedSlice(bytes, offset, size) {
    assert(Number.isSafeInteger(offset) && offset >= 0);
    assert(Number.isSafeInteger(size) && size > 0 && offset + size <= bytes.length);
    return bytes.subarray(offset, offset + size);
}

function imageBytes(asset, image) {
    if (image.uri !== undefined) {
        assert.equal(path.extname(asset.file), '.gltf', 'GLB image must be embedded');
        return readUri(asset, image.uri);
    }
    assert.equal(path.extname(asset.file), '.glb', 'glTF image must be portable as a sidecar');
    assert.equal(image.mimeType, 'image/png');
    const view = asset.json.bufferViews[image.bufferView];
    return checkedSlice(bufferBytes(asset, view.buffer), view.byteOffset ?? 0, view.byteLength);
}

function pixelChannels(png) {
    assert.equal(png.readUInt32BE(16), 1);
    assert.equal(png.readUInt32BE(20), 1);
    const depth = png[24];
    assert([8, 16].includes(depth));
    assert([2, 6].includes(png[25]));
    const chunks = [];
    for (let offset = 8; offset + 12 <= png.length;) {
        const length = png.readUInt32BE(offset);
        if (png.toString('ascii', offset + 4, offset + 8) === 'IDAT') chunks.push(png.subarray(offset + 8, offset + 8 + length));
        offset += length + 12;
    }
    const row = inflateSync(Buffer.concat(chunks));
    // A one-pixel first row has no left or upper neighbors to affect any PNG filter.
    return depth === 8 ? [row[1], row[2], row[3]] : [row.readUInt16BE(1), row.readUInt16BE(3), row.readUInt16BE(5)].map(value => Math.round(value / 257));
}

function createPbrFixture(target) {
    const fbx = fs.readFileSync(texturedFixture, 'utf8')
        .replace(/(Material: 31,[\s\S]*?ShadingModel: )"lambert"/, '$1""')
        .replace(/(Material: 31,[\s\S]*?Properties70:  \{)/, '$1\n\t\t\tP: "3dsMax|ClassIDa", "int", "Integer", "",3490651648\n\t\t\tP: "3dsMax|ClassIDb", "int", "Integer", "",3195528448')
        .replace('P: "UVSet", "KString", "", "", "SecondaryUV"', 'P: "UVSet", "KString", "", "", "PrimaryUV"\n\t\t\tP: "WrapModeU", "enum", "", "",1')
        .replace('C: "OP",41,31,"DiffuseColor"', 'C: "OP",40,31,"3dsMax|main|roughness"\n\tC: "OP",41,31,"3dsMax|main|metalness"');
    fs.writeFileSync(target, fbx);
}

function checkTexturedQuad(asset, relaxed = false) {
    const scene = asset.json;
    assert.equal(scene.asset.version, '2.0');
    assert.equal(scene.meshes.length, 1);
    const primitives = scene.meshes[0].primitives;
    assert.equal(primitives.length, 2, 'Each FBX material slot must produce a separate primitive');
    assert.notEqual(primitives[0].material, primitives[1].material);
    const seen = new Set();
    for (const primitive of primitives) {
        assert.equal(primitive.mode ?? 4, 4);
        assert.equal(scene.accessors[primitive.indices].count, 3);
        assert('POSITION' in primitive.attributes && 'NORMAL' in primitive.attributes);
        assert('TEXCOORD_0' in primitive.attributes && 'TEXCOORD_1' in primitive.attributes);
        const material = scene.materials[primitive.material];
        const pbr = material.pbrMetallicRoughness;
        const color = pbr?.baseColorTexture;
        if (!color && relaxed) {
            assert.equal(material.name, 'ExternalColor');
            continue;
        }
        assert(color, `Missing texture binding on ${material.name}`);
        const { source, sampler } = scene.textures[color.index];
        const image = scene.images[source];
        if (material.name === 'ExternalColor') {
            assert.equal(color.texCoord ?? 0, 0);
            assert.deepEqual(imageBytes(asset, image), externalImage);
            assert.equal(scene.samplers[sampler].wrapS, 33071, 'External texture wrap U must be clamped');
            assert.equal(scene.samplers[sampler].wrapT ?? 10497, 10497, 'External texture wrap V must repeat');
        } else {
            assert.equal(material.name, 'EmbeddedColor');
            assert.equal(color.texCoord, 1, 'Embedded texture must use its named UV set');
            assert.deepEqual(imageBytes(asset, image), embeddedImage);
        }
        seen.add(material.name);
    }
    assert.deepEqual([...seen].sort(), relaxed ? ['EmbeddedColor'] : ['EmbeddedColor', 'ExternalColor']);
}

function checkMeshopt(asset) {
    const { extensionsUsed, extensionsRequired, bufferViews } = asset.json;
    assert(extensionsUsed?.includes(meshoptExtension));
    assert(extensionsRequired?.includes(meshoptExtension));
    const streams = bufferViews.filter(view => view.extensions?.[meshoptExtension]);
    assert(streams.length > 0, 'Meshopt mode produced no compressed buffer views');
    for (const view of streams) {
        const stream = view.extensions[meshoptExtension];
        assert(['ATTRIBUTES', 'TRIANGLES', 'INDICES'].includes(stream.mode));
        assert.equal(stream.byteStride * stream.count, view.byteLength);
        checkedSlice(bufferBytes(asset, stream.buffer), stream.byteOffset ?? 0, stream.byteLength);
    }
}

function readAccessor(asset, index, components, componentType = 5126) {
    const accessor = asset.json.accessors[index];
    assert.equal(accessor.componentType, componentType);
    const view = asset.json.bufferViews[accessor.bufferView];
    const data = checkedSlice(bufferBytes(asset, view.buffer), view.byteOffset ?? 0, view.byteLength);
    const base = accessor.byteOffset ?? 0;
    const elementBytes = componentType === 5126 ? 4 : 2;
    const stride = view.byteStride ?? components * elementBytes;
    return Array.from({ length: accessor.count * components }, (_, index) => {
        const element = Math.floor(index / components);
        const component = index % components;
        const offset = base + element * stride + component * elementBytes;
        return componentType === 5126 ? data.readFloatLE(offset) : data.readUInt16LE(offset);
    });
}

function matrixPoint(matrix, point) {
    return [0, 1, 2].map(axis => point.reduce((value, coord, col) => value + coord * matrix[col * 4 + axis], matrix[12 + axis]));
}

function cross(a, b) {
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}

function localPoint(point, node) {
    if (node.matrix) return matrixPoint(node.matrix, point);
    const scaled = point.map((value, axis) => value * (node.scale?.[axis] ?? 1));
    const rotation = node.rotation ?? [0, 0, 0, 1];
    const uv = cross(rotation, scaled);
    const uuv = cross(rotation, uv);
    return scaled.map((value, axis) => value + 2 * (rotation[3] * uv[axis] + uuv[axis]) + (node.translation?.[axis] ?? 0));
}

function checkBindPose(asset, skin, primitive, bind, weights) {
    const { nodes } = asset.json;
    const parent = new Map();
    nodes.forEach((node, index) => (node.children ?? []).forEach(child => parent.set(child, index)));
    const positions = readAccessor(asset, primitive.attributes.POSITION, 3);
    const joints = readAccessor(asset, primitive.attributes.JOINTS_0, 4, 5123);
    const world = [];
    for (let vertex = 0; vertex < positions.length / 3; ++vertex) {
        const position = positions.slice(vertex * 3, vertex * 3 + 3);
        const result = [0, 0, 0];
        for (let influence = vertex * 4; influence < vertex * 4 + 4; ++influence) {
            if (!weights[influence]) continue;
            const joint = joints[influence];
            let transformed = matrixPoint(bind.slice(joint * 16, joint * 16 + 16), position);
            for (let node = skin.joints[joint]; node !== undefined; node = parent.get(node)) {
                transformed = localPoint(transformed, nodes[node]);
            }
            transformed.forEach((value, axis) => { result[axis] += weights[influence] * value; });
        }
        world.push(result);
    }
    const expectedExtent = [1, 2, 0];
    for (const [axis, extent] of expectedExtent.entries()) {
        const coordinates = world.map(point => point[axis]);
        const actual = Math.max(...coordinates) - Math.min(...coordinates);
        assert(Math.abs(actual - extent) < 1e-4, `Bind-pose extent on axis ${axis} was ${actual}, expected ${extent}`);
    }
}

async function compareDecodedMesh(compatible, compressed, decoderPath) {
    const { MeshoptDecoder } = await import(pathToFileURL(decoderPath).href);
    assert(MeshoptDecoder?.supported, 'Meshopt decoder unavailable');
    await MeshoptDecoder.ready;
    assert.equal(compressed.json.accessors.length, compatible.json.accessors.length);

    for (let i = 0; i < compressed.json.accessors.length; ++i) {
        const accessor = compressed.json.accessors[i];
        const view = compressed.json.bufferViews[accessor.bufferView];
        const stream = view.extensions?.[meshoptExtension];
        if (!stream) continue;
        const expectedAccessor = compatible.json.accessors[i];
        const expectedView = compatible.json.bufferViews[expectedAccessor.bufferView];
        const source = checkedSlice(bufferBytes(compressed, stream.buffer), stream.byteOffset ?? 0, stream.byteLength);
        const decoded = Buffer.alloc(view.byteLength);
        MeshoptDecoder.decodeGltfBuffer(decoded, stream.count, stream.byteStride, source, stream.mode, stream.filter);
        const expected = checkedSlice(bufferBytes(compatible, expectedView.buffer), expectedView.byteOffset ?? 0, expectedView.byteLength);
        assert.equal(decoded.length, expected.length);
        if (stream.mode !== 'TRIANGLES') {
            assert.deepEqual(decoded, expected, `Accessor ${i} changed after compression`);
            continue;
        }
        const read = (bytes, index) => bytes.readUIntLE(index * stream.byteStride, stream.byteStride);
        for (let t = 0; t < stream.count; t += 3) {
            const a = [read(decoded, t), read(decoded, t + 1), read(decoded, t + 2)];
            const b = [read(expected, t), read(expected, t + 1), read(expected, t + 2)];
            assert([0, 1, 2].some(shift => a.every((value, index) => value === b[(index + shift) % 3])), `Decoded triangle ${t / 3} changed indices or winding`);
        }
    }
}

const input = path.join(run, 'input');
const modelDirectory = path.join(input, 'β-models');
const source = path.join(modelDirectory, 'Quad demo.fbx');
fs.mkdirSync(path.join(modelDirectory, 'textures'), { recursive: true });
fs.copyFileSync(texturedFixture, source);
fs.writeFileSync(path.join(modelDirectory, 'textures', 'Mát #1.png'), externalImage);

const compatibleOutput = path.join(run, 'compatible');
const report = path.join(run, 'report.json');
convert('compatible', input, compatibleOutput, ['--recursive', '--format', 'both', '--jobs', '1', '--report', report]);
const reportJson = JSON.parse(fs.readFileSync(report, 'utf8'));
assert.equal(reportJson.jobs, 1);
assert.equal(reportJson.files.length, 1);
assert.equal(reportJson.files[0].error, undefined);
assert(reportJson.files[0].geometryBytes > 0 && reportJson.files[0].textureBytes > 0);
const assetDir = path.join(compatibleOutput, 'β-models', 'Quad demo');
const compatible = ['gltf', 'glb'].map(format => readAsset(path.join(assetDir, `Quad demo.${format}`)));
for (const asset of compatible) {
    assert(!asset.json.extensionsRequired?.includes(meshoptExtension));
    checkTexturedQuad(asset);
}
console.log('PASS compatible formats, assets, materials, textures, and URI portability');

const writers = ['rapidjson', 'yyjson'].map(writer => {
    const output = path.join(run, writer);
    convert(writer, source, output, ['--format', 'both', '--jobs', '1', '--writer', writer]);
    return ['gltf', 'glb'].map(format => readAsset(path.join(output, 'Quad demo', `Quad demo.${format}`)));
});
for (let format = 0; format < writers[0].length; ++format) {
    const first = writers[0][format];
    const second = writers[1][format];
    // A JSON round trip normalizes the signed zero representations used by the writers.
    const normalize = asset => JSON.parse(JSON.stringify(asset.json));
    assert.deepEqual(normalize(first), normalize(second));
    assert.deepEqual(bufferBytes(first, 0), bufferBytes(second, 0));
    checkTexturedQuad(first);
    checkTexturedQuad(second);
}
console.log('PASS RapidJSON and yyjson export parity');

const pbrInput = path.join(run, 'pbr-input');
fs.mkdirSync(pbrInput);
const pbrSource = path.join(pbrInput, 'Pbr.fbx');
createPbrFixture(pbrSource);
const pbrOutput = path.join(run, 'pbr-output');
convert('pbr-channels', pbrSource, pbrOutput, ['--texture-root', modelDirectory]);
const pbrAsset = readAsset(path.join(pbrOutput, 'Pbr', 'Pbr.glb'));
const pbrMaterial = pbrAsset.json.materials.find(material => material.name === 'EmbeddedColor');
const packed = pbrMaterial.pbrMetallicRoughness.metallicRoughnessTexture;
assert(packed, 'Missing metallic-roughness texture');
const packedImage = pbrAsset.json.images[pbrAsset.json.textures[packed.index].source];
assert.deepEqual(pixelChannels(imageBytes(pbrAsset, packedImage)), [255, 160, 15], 'Incorrect roughness or metalness channel');
console.log('PASS metallic-roughness packing in linear channels');

const concurrentOutput = path.join(run, 'concurrent');
convert('concurrent', input, concurrentOutput, ['--recursive', '--format', 'both', '--jobs', '4']);
const relativeAsset = path.relative(compatibleOutput, assetDir);
for (const entry of fs.readdirSync(assetDir, { recursive: true, withFileTypes: true })) {
    if (!entry.isFile()) continue;
    const relative = path.relative(assetDir, path.join(entry.parentPath, entry.name));
    assert.deepEqual(fs.readFileSync(path.join(concurrentOutput, relativeAsset, relative)), fs.readFileSync(path.join(assetDir, relative)), `Thread-sensitive output at ${relative}`);
}
convert('collision', input, compatibleOutput, ['--recursive', '--format', 'both'], false);
for (const asset of compatible) checkTexturedQuad(readAsset(asset.file));
console.log('PASS byte determinism and refusal to overwrite existing output');

const meshoptOutput = path.join(run, 'meshopt');
convert('meshopt', source, meshoptOutput, ['--format', 'both', '--compression', 'meshopt']);
const compressed = ['gltf', 'glb'].map(format => readAsset(path.join(meshoptOutput, 'Quad demo', `Quad demo.${format}`)));
for (const asset of compressed) {
    checkMeshopt(asset);
    checkTexturedQuad(asset);
}
if (options['--meshopt-decoder']) {
    for (let i = 0; i < compressed.length; ++i) await compareDecodedMesh(compatible[i], compressed[i], options['--meshopt-decoder']);
    console.log('PASS independent meshopt decode and geometry comparison');
} else {
    console.log('PASS compressed geometry metadata and byte ranges (optional decoder omitted)');
}

const missingInput = path.join(run, 'bad-input');
fs.mkdirSync(missingInput);
const missingSource = path.join(missingInput, 'Missing.fbx');
fs.copyFileSync(texturedFixture, missingSource);
fs.writeFileSync(path.join(missingInput, 'Corrupt.fbx'), 'this is not an FBX file');
const failedOutput = path.join(run, 'failed');
convert('failed-batch', missingInput, failedOutput, [], false);
for (const basename of ['Missing', 'Corrupt']) assert(!fs.existsSync(path.join(failedOutput, basename)), `${basename} was partially published`);

const relaxedOutput = path.join(run, 'relaxed');
convert('allow-missing', missingSource, relaxedOutput, ['--allow-missing-textures']);
checkTexturedQuad(readAsset(path.join(relaxedOutput, 'Missing', 'Missing.glb')), true);
convert('strict', missingSource, path.join(run, 'strict'), ['--allow-missing-textures', '--strict'], false);
const textureRootOutput = path.join(run, 'texture-root');
convert('texture-root', missingSource, textureRootOutput, ['--texture-root', modelDirectory]);
checkTexturedQuad(readAsset(path.join(textureRootOutput, 'Missing', 'Missing.glb')));

const duplicateRoot = path.join(run, 'duplicate-texture-root');
fs.cpSync(path.join(modelDirectory, 'textures'), path.join(duplicateRoot, 'textures'), { recursive: true });
convert('ambiguous-texture', missingSource, path.join(run, 'ambiguous-output'), ['--texture-root', modelDirectory, '--texture-root', duplicateRoot], false);

const fbxMediaOutput = path.join(run, 'fbx-media-output');
fs.mkdirSync(path.join(missingInput, 'Missing.fbm'));
fs.writeFileSync(path.join(missingInput, 'Missing.fbm', 'Mát #1.png'), externalImage);
convert('partially-successful-batch', missingInput, fbxMediaOutput, ['--jobs', '4'], false);
assert(!fs.existsSync(path.join(fbxMediaOutput, 'Corrupt')));
checkTexturedQuad(readAsset(path.join(fbxMediaOutput, 'Missing', 'Missing.glb')));

const blockedOutput = path.join(run, 'blocked-output');
fs.writeFileSync(blockedOutput, 'keep');
convert('failed-write', source, blockedOutput, [], false);
assert.equal(fs.readFileSync(blockedOutput, 'utf8'), 'keep');
console.log('PASS malformed FBX, texture roots, ambiguity, .fbm lookup, strict mode, and failed writes');

const riggedAssets = [];
if (options['--blender']) {
    const blenderOutput = path.join(run, 'Rigged.fbx');
    command('blender-fixture', options['--blender'], ['--background', '--factory-startup', '--python-exit-code', '1', '--python', riggedFixture, '--', blenderOutput], true, { ...process.env, BLENDER_USER_RESOURCES: path.join(run, 'blender-user') });
    const riggedOutput = path.join(run, 'rigged');
    convert('rigged', blenderOutput, riggedOutput, ['--format', 'both']);
    for (const format of ['gltf', 'glb']) {
        const asset = readAsset(path.join(riggedOutput, 'Rigged', `Rigged.${format}`));
        const skin = asset.json.skins[0];
        assert.equal(skin.joints.length, 2);
        assert.equal(asset.json.accessors[skin.inverseBindMatrices].count, 2);
        const bind = readAccessor(asset, skin.inverseBindMatrices, 16);
        assert(bind.every(Number.isFinite));
        assert.equal(bind[15], 1);
        assert.equal(bind[31], 1);
        const primitive = asset.json.meshes.flatMap(mesh => mesh.primitives).find(p => 'JOINTS_0' in p.attributes);
        assert(primitive && 'WEIGHTS_0' in primitive.attributes, 'Skin attributes missing');
        const weights = readAccessor(asset, primitive.attributes.WEIGHTS_0, 4);
        for (let v = 0; v < weights.length; v += 4) assert(Math.abs(weights.slice(v, v + 4).reduce((sum, n) => sum + n, 0) - 1) < 1e-6);
        assert(weights.some(weight => Math.abs(weight - 0.75) < 1e-6));
        checkBindPose(asset, skin, primitive, bind, weights);
        assert(primitive.targets.some(target => 'POSITION' in target), 'Morph positions missing');
        const clip = asset.json.animations.find(animation => animation.channels.some(channel => channel.target.path === 'weights'));
        assert(clip, 'Missing morph weight track');
        const animation = name => clip.samplers[clip.channels.find(channel => channel.target.path === name)?.sampler];
        assert(animation('rotation'), 'Missing joint rotation track');
        const morphTimes = readAccessor(asset, animation('weights').input, 1);
        const morphWeights = readAccessor(asset, animation('weights').output, 1);
        assert(morphTimes.every((time, index) => index === 0 ? time >= 0 : time > morphTimes[index - 1]));
        assert(Math.abs(morphTimes.at(-1) - 0.5) < 1e-4);
        assert(Math.abs(morphWeights[0]) < 1e-6 && Math.abs(morphWeights.at(-1)) < 1e-6);
        assert(Math.abs(Math.max(...morphWeights) - 1) < 1e-4);
        assert.equal(asset.json.cameras.length, 1);
        assert.equal(asset.json.extensions.KHR_lights_punctual.lights[0].type, 'spot');
        riggedAssets.push(asset);
    }
    console.log('PASS Blender binary FBX, skin, animation, morph, light, and camera');
}

const cachedValidator = path.join(workspace, '.egp-data', 'cache', 'fbx2gltf', 'gltf-validator', 'module.mjs');
const validatorPath = options['--validator'] ? path.join(options['--validator'], 'module.mjs') : cachedValidator;
if (options['--validator'] || fs.existsSync(cachedValidator)) {
    const { validateBytes } = await import(pathToFileURL(validatorPath).href);
    for (const [index, asset] of [...compatible, ...compressed, ...riggedAssets].entries()) {
        const result = await validateBytes(new Uint8Array(fs.readFileSync(asset.file)), {
            uri: path.basename(asset.file),
            writeTimestamp: false,
            externalResourceFunction: async uri => new Uint8Array(readUri(asset, uri)),
        });
        fs.writeFileSync(path.join(run, `validator-${index}.json`), JSON.stringify(result, null, 2));
        assert.equal(result.issues.numErrors, 0, JSON.stringify(result.issues, null, 2));
    }
    console.log('PASS Khronos glTF Validator');
}

if (options['--editor']) {
    const project = path.join(run, 'godot-project');
    fs.mkdirSync(project);
    fs.writeFileSync(path.join(project, 'project.godot'), 'config_version=5\n\n[application]\nconfig/name="Converter Verification"\n\n[physics]\n2d/physics_engine="Dummy"\n3d/physics_engine="Dummy"\n');
    fs.cpSync(assetDir, path.join(project, 'assets'), { recursive: true });
    if (riggedAssets.length) fs.cpSync(path.dirname(riggedAssets[0].file), path.join(project, 'rigged'), { recursive: true });
    const editorProcessEnv = { ...process.env };
    // Godot's Windows editor uses these process-local paths for its user and editor cache data.
    for (const name of Object.keys(editorProcessEnv)) {
        if (/^(local)?appdata$/i.test(name)) delete editorProcessEnv[name];
    }
    editorProcessEnv.APPDATA = path.join(run, 'godot-roaming');
    editorProcessEnv.LOCALAPPDATA = path.join(run, 'godot-local');
    fs.mkdirSync(editorProcessEnv.APPDATA);
    fs.mkdirSync(editorProcessEnv.LOCALAPPDATA);
    const result = command('egp-import', options['--editor'], ['--headless', '--path', project, '--import'], true, editorProcessEnv);
    const editorLog = stripVTControlCharacters(`${result.stdout}\n${result.stderr}`);
    assert(!/^\s*(?:SCRIPT )?ERROR:/m.test(editorLog), 'EGP import emitted an error');
    const imported = fs.readdirSync(path.join(project, '.godot', 'imported'));
    assert(imported.some(file => file.startsWith('Quad demo.gltf-') && file.endsWith('.scn')));
    assert(imported.some(file => file.startsWith('Quad demo.glb-') && file.endsWith('.scn')));
    if (riggedAssets.length) {
        assert(imported.some(file => file.startsWith('Rigged.gltf-') && file.endsWith('.scn')));
        assert(imported.some(file => file.startsWith('Rigged.glb-') && file.endsWith('.scn')));
    }
    console.log('PASS matching EGP headless import');
}
