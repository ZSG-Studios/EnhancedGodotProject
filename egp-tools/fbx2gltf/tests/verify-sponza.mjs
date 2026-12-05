import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const [convertedPath, publisherPath] = process.argv.slice(2);
if (!convertedPath || !publisherPath) {
    console.log('Usage: node verify-sponza.mjs <converted.gltf> <Intel NewSponza_Main_glTF_003.gltf>');
    process.exit(2);
}

const converted = JSON.parse(fs.readFileSync(convertedPath, 'utf8'));
const publisher = JSON.parse(fs.readFileSync(publisherPath, 'utf8'));
const publisherMaterials = new Map(publisher.materials.map(material => [material.name, material]));
const renderedStone = new Set([
    'arch_stone_wall_01', 'stones_01_tile', 'stone_trims_01', 'column_brickwall_01', 'ornament_lion',
]);
const expectedRgba = [1, 1, 1, 1];
const epsilon = 1e-6;
let stoneVariants = 0;
let decalVariants = 0;
let normalVariants = 0;
for (const material of converted.materials) {
    const original = publisherMaterials.get(material.name);
    const metalRough = material.pbrMetallicRoughness;
    if (material.normalTexture) {
        assert((material.normalTexture.scale ?? 1) > 0, material.name + ' disabled its normal map');
        normalVariants++;
    }
    if (renderedStone.has(material.name)) {
        assert(original?.pbrMetallicRoughness.baseColorTexture, material.name);
        assert(metalRough.baseColorTexture, material.name + ' lost its base-color map');
        assert(metalRough.metallicRoughnessTexture, material.name + ' lost its metallic-roughness map');
        assert.deepEqual(metalRough.baseColorFactor ?? expectedRgba,
            original.pbrMetallicRoughness.baseColorFactor ?? expectedRgba, material.name + ' changed base-color tint');
        assert.equal(metalRough.metallicFactor ?? 1, original.pbrMetallicRoughness.metallicFactor ?? 1,
            material.name + ' changed metallic-map contribution');
        assert.equal(metalRough.roughnessFactor ?? 1, original.pbrMetallicRoughness.roughnessFactor ?? 1,
            material.name + ' changed roughness-map contribution');
        stoneVariants++;
    }
    if (material.name === 'dirt_decal') {
        assert.equal(material.alphaMode, 'BLEND');
        assert(metalRough.baseColorTexture, 'Dirt decal lost its color and opacity mask');
        const referenceAlpha = publisherMaterials.get('dirt_decal').pbrMetallicRoughness.baseColorFactor[3];
        assert(Math.abs(metalRough.baseColorFactor[3] - referenceAlpha) < epsilon, 'Dirt decal changed opacity');
        assert(!material.extensions?.KHR_materials_transmission, 'Dirt decal still uses refraction');
        decalVariants++;
    }
}

assert(stoneVariants >= renderedStone.size, 'Sponza stone materials missing');
assert(decalVariants > 0 && normalVariants > 0, 'Sponza decal or normal maps missing');
for (const sampler of converted.samplers) {
    assert.equal(sampler.magFilter, 9729);
    assert.equal(sampler.minFilter, 9987);
}
for (const image of converted.images) {
    const resolved = path.resolve(path.dirname(convertedPath), decodeURIComponent(image.uri));
    assert(fs.statSync(resolved).size > 0, 'Missing texture at ' + resolved);
}
let triangleCount = 0;
const meshes = converted.nodes.filter(node => node.mesh !== undefined);
for (const node of meshes) {
    for (const primitive of converted.meshes[node.mesh].primitives) {
        if ((primitive.mode ?? 4) !== 4) continue;
        const count = converted.accessors[primitive.indices ?? primitive.attributes.POSITION].count;
        assert.equal(count % 3, 0);
        triangleCount += count / 3;
    }
}
assert.equal(meshes.length, 115);
assert.equal(triangleCount, 3747022);
console.log(JSON.stringify({ meshes: meshes.length, triangleCount, stoneVariants, normalVariants,
    decalVariants, linkedImages: converted.images.length }, null, 2));
