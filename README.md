# ComfyUI Universal Workflow Generator

This directory contains the essential files for the Universal ComfyUI Workflow Generator system.

## Essential Files

1. **`flux.json`** - Flux model workflow configuration
2. **`qwen.json`** - Qwen model workflow configuration
3. **`lumina.json`** - Lumina model workflow configuration
4. **`juggernaut.json`** - Juggernaut XL model workflow configuration
5. **`prompts.json`** - Centralized prompts configuration for all models
6. **`universal-workflow-generator.py`** - Main Python script to generate images

## Usage

### Generate with any model:
```bash
python3 universal-workflow-generator.py -i flux.json -p "cyberpunk cityscape at night"
python3 universal-workflow-generator.py -i qwen.json -p "portrait of a young woman"
python3 universal-workflow-generator.py -i lumina.json -p "aurora borealis over mountains"
python3 universal-workflow-generator.py -i juggernaut.json -p "futuristic cityscape"
```

### Generate using predefined prompts:
```bash
python3 universal-workflow-generator.py --list-prompts
python3 universal-workflow-generator.py --prompt-id flux_abstract_1
python3 universal-workflow-generator.py --prompt-id qwen_portrait_1
python3 universal-workflow-generator.py --prompt-id lumina_nature_1
python3 universal-workflow-generator.py --prompt-id juggernaut_cyberpunk_1
```

## Everything Else

All other files, documentation, test scripts, and generated images have been moved to the `stuff/` directory for better organization.

To access these files:
```bash
cd stuff/
```

The `stuff/` directory contains:
- All demo scripts and test files
- Documentation and guides
- Previously generated images and test outputs
- Old tests and experimental files