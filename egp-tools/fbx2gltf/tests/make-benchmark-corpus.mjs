import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const [output, rigged] = process.argv.slice(2);
if (!output || !rigged) {
    console.error('Usage: node make-benchmark-corpus.mjs <output-directory> <rigged-fixture.fbx>');
    process.exit(2);
}

const fixtures = path.join(path.dirname(fileURLToPath(import.meta.url)), 'fixtures');
const texturedQuad = path.join(fixtures, 'textured-quad.fbx');
const header = fs.readFileSync(texturedQuad, 'utf8').split('Objects:')[0];
const externalImage = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNYoCECAAJIAN3qAOC+AAAAAElFTkSuQmCC', 'base64');

function makeScene(side, instances) {
    const points = [];
    const faces = [];
    const uv = [];
    for (let y = 0; y <= side; y++) {
        for (let x = 0; x <= side; x++) {
            points.push(x, y, (0.12 * Math.sin(x * 0.17) * Math.cos(y * 0.22)).toFixed(5));
            uv.push((x / side).toFixed(7), (y / side).toFixed(7));
            if (x === side || y === side) continue;
            const lower = y * (side + 1) + x;
            const upper = lower + side + 1;
            faces.push(lower, lower + 1, upper + 1, -upper - 1);
        }
    }

    const objects = [];
    const links = [];
    for (let i = 0; i < instances; i++) {
        const id = 100 + i;
        objects.push(`Model: ${id}, "Model::MátSurface ${i}", "Mesh" {
            Version: 232
            Properties70: {
                P: "Lcl Translation", "Lcl Translation", "", "A",${i * 2},${i % 73},${i % 29}
            }
            Shading: T
        }`);
        links.push(`C: "OO",${id},0\nC: "OO",10,${id}`);
    }

    return `${header}
Objects: {
    Geometry: 10, "Geometry::Grid", "Mesh" {
        Vertices: *${points.length} { a: ${points.join(',')} }
        PolygonVertexIndex: *${faces.length} { a: ${faces.join(',')} }
        GeometryVersion: 124
        LayerElementUV: 0 {
            Version: 101
            Name: "Grid UV"
            MappingInformationType: "ByVertice"
            ReferenceInformationType: "Direct"
            UV: *${uv.length} { a: ${uv.join(',')} }
        }
        Layer: 0 {
            Version: 100
            LayerElement: {
                Type: "LayerElementUV"
                TypedIndex: 0
            }
        }
    }
    ${objects.join('\n')}
}
Connections: {
    ${links.join('\n')}
}
`;
}

fs.mkdirSync(output, { recursive: true });
fs.writeFileSync(path.join(output, 'Large static grid.fbx'), makeScene(256, 1), { flag: 'wx' });
fs.writeFileSync(path.join(output, 'Many instanced nodes.fbx'), makeScene(1, 8000), { flag: 'wx' });
fs.copyFileSync(rigged, path.join(output, 'Rigged.fbx'), fs.constants.COPYFILE_EXCL);

const mixed = path.join(output, 'Mixed assets');
fs.mkdirSync(path.join(mixed, 'textures'), { recursive: true });
fs.writeFileSync(path.join(mixed, 'textures', 'Mát #1.png'), externalImage, { flag: 'wx' });
fs.copyFileSync(rigged, path.join(mixed, 'Rigged.fbx'), fs.constants.COPYFILE_EXCL);

const grids = [8, 16, 32, 48, 64];
for (const side of grids) {
    fs.writeFileSync(path.join(mixed, `Terrain ${side}.fbx`), makeScene(side, 1), { flag: 'wx' });
}
for (let i = 1; i <= 32; ++i) {
    fs.copyFileSync(texturedQuad, path.join(mixed, `Texture pair ${i}.fbx`), fs.constants.COPYFILE_EXCL);
}
console.log(`Created 4 benchmark cases in ${path.resolve(output)}`);
