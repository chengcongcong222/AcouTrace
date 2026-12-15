% Run from the topic root after local verification. No time or gain fit.
base = pwd;
upstream = fullfile(base,'datasets','raw','official-estimate');
[rc,rev] = system(sprintf('git -C "%s" rev-parse HEAD',upstream));
assert(rc == 0 && strcmp(strtrim(rev),'41e4f6c2ff2416353e7e5c7830ff192dfe6cae82'));
assert(isfile(fullfile(base,'datasets','raw','LF_R1_cycle01.wav')));
addpath(fullfile(upstream,'src'),fullfile(upstream,'examples'));
cd(fullfile(base,'datasets','raw'));
assert(~isfile('sfi_example.mat') && ~isfile('sfi_example.pdf'),'Keep preceding reference');
sfi_smart_ocean
