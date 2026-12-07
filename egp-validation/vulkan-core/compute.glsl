#version 450
layout(local_size_x=4, local_size_y=1, local_size_z=1) in;
layout(set=0, binding=0, std430) readonly buffer InputWords { uint words[]; } input_words;
layout(set=0, binding=1, std430) buffer OutputWords { uint words[]; } output_words;
void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i < 4u) {
        output_words.words[i + 1u] = input_words.words[i + 1u] * 7u + (i + 1u) * 13u;
    }
}
