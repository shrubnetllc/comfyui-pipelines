#!/usr/bin/env python3
"""
Universal ComfyUI Workflow Generator
Generic script that works with any ComfyUI JSON workflow file
Can use prompts from prompts.json or command line arguments
"""

import json
import urllib.request
import urllib.parse
import sys
import time
import os
import random
import argparse
from typing import Dict, Optional
from pathlib import Path

# Server configuration
SERVER_ADDRESS = "192.168.0.49:8188"
CLIENT_ID = "universal_generator"

class UniversalWorkflowGenerator:
    def __init__(self, json_file: str, output_dir: Optional[str] = None):
        """Initialize the universal generator with a JSON workflow file"""
        self.json_file = json_file
        self.json_name = Path(json_file).stem
        
        # Create output directory based on JSON file name if not specified
        if output_dir is None:
            self.output_dir = f"./{self.json_name}"
        else:
            self.output_dir = output_dir
            
        self._create_output_directory()
        
        # Load the workflow template
        with open(json_file, 'r') as f:
            self.workflow_template = json.load(f)
    
    def _create_output_directory(self):
        """Create output directory if it doesn't exist"""
        os.makedirs(self.output_dir, exist_ok=True)
    
    def _find_nodes_by_class(self, workflow: Dict, class_type: str) -> list:
        """Find all nodes of a specific class type"""
        nodes = []
        for node_id, node_data in workflow.items():
            if node_data.get("class_type") == class_type:
                nodes.append(node_id)
        return nodes
    
    def _update_text_nodes(self, workflow: Dict, prompt: str, negative_prompt: str = "") -> Dict:
        """Update text encoding nodes with new prompts"""
        # Make a copy of the workflow
        updated_workflow = json.loads(json.dumps(workflow))
        
        # Find CLIPTextEncode nodes
        text_encode_nodes = self._find_nodes_by_class(updated_workflow, "CLIPTextEncode")
        
        if len(text_encode_nodes) >= 2:
            # Assume first is positive, second is negative
            updated_workflow[text_encode_nodes[0]]["inputs"]["text"] = prompt
            updated_workflow[text_encode_nodes[1]]["inputs"]["text"] = negative_prompt
        elif len(text_encode_nodes) == 1:
            # Only one text encode node, assume it's positive
            updated_workflow[text_encode_nodes[0]]["inputs"]["text"] = prompt
        
        return updated_workflow
    
    def _update_seed_and_filename(self, workflow: Dict, seed: Optional[int] = None) -> Dict:
        """Update seed and filename in the workflow"""
        # Make a copy of the workflow
        updated_workflow = json.loads(json.dumps(workflow))
        
        # Find KSampler nodes and update seed
        ksampler_nodes = self._find_nodes_by_class(updated_workflow, "KSampler")
        if ksampler_nodes:
            if seed is None:
                seed = random.randint(0, 1000000)
            updated_workflow[ksampler_nodes[0]]["inputs"]["seed"] = seed
        
        # Find SaveImage nodes and update filename
        save_image_nodes = self._find_nodes_by_class(updated_workflow, "SaveImage")
        if save_image_nodes:
            # Use JSON filename as prefix
            prefix = f"{self.json_name}_{seed if seed else int(time.time())}"
            updated_workflow[save_image_nodes[0]]["inputs"]["filename_prefix"] = prefix
        
        return updated_workflow
    
    def _update_resolution(self, workflow: Dict, width: int, height: int) -> Dict:
        """Update resolution in the workflow"""
        # Make a copy of the workflow
        updated_workflow = json.loads(json.dumps(workflow))
        
        # Find EmptyLatentImage nodes and update resolution
        latent_nodes = self._find_nodes_by_class(updated_workflow, "EmptyLatentImage")
        for node_id in latent_nodes:
            updated_workflow[node_id]["inputs"]["width"] = width
            updated_workflow[node_id]["inputs"]["height"] = height
        
        return updated_workflow
    
    def _update_sampling_params(self, workflow: Dict, steps: Optional[int] = None, 
                              cfg: Optional[float] = None, sampler: Optional[str] = None,
                              scheduler: Optional[str] = None) -> Dict:
        """Update sampling parameters in the workflow"""
        # Make a copy of the workflow
        updated_workflow = json.loads(json.dumps(workflow))
        
        # Find KSampler nodes and update parameters
        ksampler_nodes = self._find_nodes_by_class(updated_workflow, "KSampler")
        for node_id in ksampler_nodes:
            if steps is not None:
                updated_workflow[node_id]["inputs"]["steps"] = steps
            if cfg is not None:
                updated_workflow[node_id]["inputs"]["cfg"] = cfg
            if sampler is not None:
                updated_workflow[node_id]["inputs"]["sampler_name"] = sampler
            if scheduler is not None:
                updated_workflow[node_id]["inputs"]["scheduler"] = scheduler
        
        return updated_workflow
    
    def create_workflow(self, prompt: str, negative_prompt: str = "", seed: Optional[int] = None,
                       width: int = 1024, height: int = 1024, steps: Optional[int] = None,
                       cfg: Optional[float] = None, sampler: Optional[str] = None,
                       scheduler: Optional[str] = None) -> Dict:
        """Create workflow with updated prompts, seed, and parameters"""
        # Start with the template
        workflow = json.loads(json.dumps(self.workflow_template))
        
        # Update text nodes
        workflow = self._update_text_nodes(workflow, prompt, negative_prompt)
        
        # Update seed and filename
        workflow = self._update_seed_and_filename(workflow, seed)
        
        # Update resolution
        workflow = self._update_resolution(workflow, width, height)
        
        # Update sampling parameters
        workflow = self._update_sampling_params(workflow, steps, cfg, sampler, scheduler)
        
        return workflow
    
    def queue_prompt(self, workflow: Dict) -> Optional[str]:
        """Queue a prompt and return the prompt ID"""
        p = {"prompt": workflow, "client_id": CLIENT_ID}
        data = json.dumps(p).encode('utf-8')
        req = urllib.request.Request(f"http://{SERVER_ADDRESS}/prompt", data=data)
        req.add_header('Content-Type', 'application/json')
        
        try:
            with urllib.request.urlopen(req) as response:
                result = json.loads(response.read())
                return result.get('prompt_id')
        except Exception as e:
            print(f"Error queuing prompt: {e}")
            return None
    
    def get_history(self, prompt_id: str) -> Optional[Dict]:
        """Get the history for a specific prompt"""
        try:
            with urllib.request.urlopen(f"http://{SERVER_ADDRESS}/history/{prompt_id}") as response:
                return json.loads(response.read())
        except Exception as e:
            print(f"Error getting history: {e}")
            return None
    
    def download_image(self, filename: str, subfolder: str = "") -> Optional[str]:
        """Download an image from ComfyUI server and save locally"""
        # Build URL
        params = {"filename": filename}
        if subfolder:
            params["subfolder"] = subfolder
        params["type"] = "output"
        
        url = f"http://{SERVER_ADDRESS}/view?" + urllib.parse.urlencode(params)
        
        try:
            # Download image
            with urllib.request.urlopen(url) as response:
                image_data = response.read()
            
            # Save locally with timestamp
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            local_filename = f"{timestamp}_{filename}"
            local_path = os.path.join(self.output_dir, local_filename)
            
            with open(local_path, 'wb') as f:
                f.write(image_data)
            
            return local_path
        except Exception as e:
            print(f"Error downloading image: {e}")
            return None
    
    def wait_for_completion(self, prompt_id: str, timeout: int = 300) -> bool:
        """Wait for a prompt to complete and download generated images"""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            history = self.get_history(prompt_id)
            if history and prompt_id in history:
                outputs = history[prompt_id].get('outputs', {})
                if outputs:
                    # Check if we have image outputs
                    for node_id, node_output in outputs.items():
                        if 'images' in node_output:
                            images = node_output['images']
                            if images:
                                print(f"\n✓ Image generated successfully!")
                                for img in images:
                                    filename = img.get('filename', 'unknown')
                                    subfolder = img.get('subfolder', '')
                                    
                                    # Download and save locally
                                    local_path = self.download_image(filename, subfolder)
                                    if local_path:
                                        print(f"  Saved locally to: {local_path}")
                                    
                                    # Also show server path
                                    server_path = f"{subfolder}/{filename}" if subfolder else filename
                                    print(f"  Server path: {server_path}")
                                
                                return True
                
                # Check if there was an error
                if 'status' in history[prompt_id]:
                    status = history[prompt_id]['status']
                    if status.get('completed', False):
                        return True
                    elif status.get('error'):
                        error_msg = f"Error: {status['error']}"
                        print(error_msg)
                        return False
            
            print(".", end="", flush=True)
            time.sleep(2)
        
        print(f"\nTimeout waiting for completion after {timeout} seconds")
        return False
    
    def generate_image(self, prompt: str, negative_prompt: str = "", seed: Optional[int] = None,
                      width: int = 1024, height: int = 1024, steps: Optional[int] = None,
                      cfg: Optional[float] = None, sampler: Optional[str] = None,
                      scheduler: Optional[str] = None) -> bool:
        """Generate an image using the specified JSON workflow"""
        print(f"Generating image with {self.json_name}: {prompt[:60]}...")
        
        # Create workflow
        workflow = self.create_workflow(
            prompt=prompt,
            negative_prompt=negative_prompt,
            seed=seed,
            width=width,
            height=height,
            steps=steps,
            cfg=cfg,
            sampler=sampler,
            scheduler=scheduler
        )
        
        # Queue the prompt
        print("Queuing generation...", end="", flush=True)
        prompt_id = self.queue_prompt(workflow)
        
        if prompt_id:
            print(f" (ID: {prompt_id})")
            print("Waiting for completion...", end="", flush=True)
            
            success = self.wait_for_completion(prompt_id, timeout=300)
            if success:
                print("✓ Image generation completed successfully!")
            else:
                print("✗ Image generation failed or timed out")
            return success
        else:
            print("\n✗ Failed to queue image generation")
            return False

def load_prompts_config(config_file: str = "./prompts.json") -> Dict:
    """Load prompts configuration from JSON file"""
    try:
        with open(config_file, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Warning: {config_file} not found. Using default prompts.")
        return {"prompts": [], "models": {}}
    except json.JSONDecodeError as e:
        print(f"Error: Could not parse {config_file}: {e}")
        return {"prompts": [], "models": {}}

def find_prompt_by_id(prompts_config: Dict, prompt_id: str) -> Optional[Dict]:
    """Find a prompt by ID in the prompts configuration"""
    for prompt in prompts_config.get("prompts", []):
        if prompt.get("id") == prompt_id:
            return prompt
    return None

def parse_resolution(resolution_str: str) -> tuple:
    """Parse resolution string like '1024x1024' into width and height"""
    try:
        parts = resolution_str.split('x')
        if len(parts) == 2:
            width = int(parts[0])
            height = int(parts[1])
            return width, height
    except ValueError:
        pass
    
    # Default resolution
    return 1024, 1024

def main():
    parser = argparse.ArgumentParser(description="Universal ComfyUI Workflow Generator")
    parser.add_argument("-i", "--input", help="Input JSON workflow file")
    parser.add_argument("-p", "--prompt", help="Positive prompt text")
    parser.add_argument("-n", "--negative", default="", help="Negative prompt text")
    parser.add_argument("-s", "--seed", type=int, help="Random seed")
    parser.add_argument("-o", "--output", help="Output directory (default: based on JSON filename)")
    parser.add_argument("-r", "--resolution", default="1024x1024", help="Resolution (e.g., 1024x1024)")
    parser.add_argument("--steps", type=int, help="Number of steps")
    parser.add_argument("--cfg", type=float, help="CFG value")
    parser.add_argument("--sampler", help="Sampler name")
    parser.add_argument("--scheduler", help="Scheduler name")
    parser.add_argument("--prompt-id", help="Use prompt from prompts.json by ID")
    parser.add_argument("--list-prompts", action="store_true", help="List available prompts from prompts.json")
    parser.add_argument("--config", default="./prompts.json", help="Path to prompts configuration file")
    
    args = parser.parse_args()
    
    # Load prompts configuration
    prompts_config = load_prompts_config(args.config)
    
    # Handle list prompts option
    if args.list_prompts:
        print("Available prompts from prompts.json:")
        print("=" * 50)
        for prompt in prompts_config.get("prompts", []):
            print(f"ID: {prompt.get('id')}")
            print(f"  Model: {prompt.get('model')}")
            print(f"  Description: {prompt.get('description', 'No description')}")
            print(f"  Prompt: {prompt.get('prompt', '')[:60]}...")
            print()
        return
    
    # Handle prompt by ID
    if args.prompt_id:
        prompt_config = find_prompt_by_id(prompts_config, args.prompt_id)
        if not prompt_config:
            print(f"Error: Prompt ID '{args.prompt_id}' not found in {args.config}")
            return 1
        
        # Use prompt configuration
        args.input = prompts_config.get("models", {}).get(prompt_config.get("model"), {}).get("json_file")
        args.prompt = prompt_config.get("prompt")
        args.negative = prompt_config.get("negative_prompt", "")
        width, height = parse_resolution(prompt_config.get("resolution", "1024x1024"))
        args.steps = prompt_config.get("steps")
        args.cfg = prompt_config.get("cfg")
        args.sampler = prompt_config.get("sampler")
        args.scheduler = prompt_config.get("scheduler")
    else:
        # Validate input file exists when not using prompt ID
        if not args.input:
            print("Error: Either --input or --prompt-id must be specified.")
            parser.parse_args(["-h"])
            return 1
        
        if not os.path.exists(args.input):
            print(f"Error: Input file '{args.input}' not found.")
            return 1
        
        # Parse resolution
        width, height = parse_resolution(args.resolution)
    
    # Create generator instance
    generator = UniversalWorkflowGenerator(args.input, args.output)
    
    print(f"Universal ComfyUI Workflow Generator")
    print("=" * 40)
    print(f"Workflow file: {args.input}")
    print(f"Output directory: {generator.output_dir}")
    
    # Generate image
    success = generator.generate_image(
        prompt=args.prompt,
        negative_prompt=args.negative,
        seed=args.seed,
        width=width,
        height=height,
        steps=args.steps,
        cfg=args.cfg,
        sampler=args.sampler,
        scheduler=args.scheduler
    )
    
    if success:
        print(f"\nImage successfully generated and saved to: {generator.output_dir}/")
    else:
        print(f"\nImage generation failed.")
        return 1

if __name__ == "__main__":
    sys.exit(main())