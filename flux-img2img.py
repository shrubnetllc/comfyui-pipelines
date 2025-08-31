#!/usr/bin/env python3
"""
Flux Img2Img Generator
Transforms images using Flux model with img2img pipeline
"""

import json
import requests
import time
import os
import sys
import base64
from pathlib import Path
import argparse

# Server configuration
SERVER_ADDRESS = "192.168.0.49:8188"
CLIENT_ID = "flux_img2img_generator"

def upload_image(image_path):
    """Upload an image to ComfyUI server"""
    print(f"Uploading image: {image_path}")
    
    try:
        with open(image_path, "rb") as f:
            files = {"image": f}
            data = {"overwrite": "true"}
            response = requests.post(f"http://{SERVER_ADDRESS}/upload/image", files=files, data=data)
            
        if response.status_code == 200:
            result = response.json()
            filename = result.get("name")
            print(f"  ✓ Image uploaded successfully: {filename}")
            return filename
        else:
            print(f"  ❌ Failed to upload image: {response.status_code}")
            print(f"  Response: {response.text}")
            return None
    except Exception as e:
        print(f"  ❌ Error uploading image: {e}")
        return None

def queue_prompt(workflow):
    """Queue a prompt and return the prompt ID"""
    p = {"prompt": workflow, "client_id": CLIENT_ID}
    data = json.dumps(p).encode('utf-8')
    headers = {'Content-Type': 'application/json'}
    
    try:
        response = requests.post(f"http://{SERVER_ADDRESS}/prompt", data=data, headers=headers)
        if response.status_code == 200:
            result = response.json()
            prompt_id = result.get('prompt_id')
            print(f"  ✓ Prompt queued successfully: {prompt_id}")
            return prompt_id
        else:
            print(f"  ❌ Failed to queue prompt: {response.status_code}")
            print(f"  Response: {response.text}")
            return None
    except Exception as e:
        print(f"  ❌ Error queuing prompt: {e}")
        return None

def get_history(prompt_id):
    """Get the history for a specific prompt"""
    try:
        response = requests.get(f"http://{SERVER_ADDRESS}/history/{prompt_id}")
        if response.status_code == 200:
            return response.json()
        else:
            return None
    except Exception as e:
        print(f"  Error getting history: {e}")
        return None

def download_image(filename, subfolder="", output_dir="./flux-img2img-output"):
    """Download an image from ComfyUI server and save locally"""
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
    
    # Build URL
    params = {"filename": filename}
    if subfolder:
        params["subfolder"] = subfolder
    params["type"] = "output"
    
    url = f"http://{SERVER_ADDRESS}/view?" + "&".join([f"{k}={v}" for k, v in params.items()])
    
    try:
        # Download image
        response = requests.get(url)
        if response.status_code == 200:
            # Save locally with timestamp
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            local_filename = f"{timestamp}_{filename}"
            local_path = os.path.join(output_dir, local_filename)
            
            with open(local_path, 'wb') as f:
                f.write(response.content)
            
            print(f"  ✓ Image downloaded successfully: {local_path}")
            return local_path
        else:
            print(f"  ❌ Failed to download image: {response.status_code}")
            return None
    except Exception as e:
        print(f"  ❌ Error downloading image: {e}")
        return None

def wait_for_completion(prompt_id, output_dir="./flux-img2img-output"):
    """Wait for a prompt to complete and download generated images"""
    print("Waiting for completion...", end="", flush=True)
    start_time = time.time()
    timeout = 300  # 5 minutes
    
    while time.time() - start_time < timeout:
        history = get_history(prompt_id)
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
                                local_path = download_image(filename, subfolder, output_dir)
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

def run_img2img(input_image_path, workflow_path, output_dir="./flux-img2img-output", denoise=None, steps=None, cfg=None, seed=None):
    """Run img2img transformation"""
    print("Flux Img2Img Generator")
    print("=" * 40)
    print(f"Input image: {input_image_path}")
    print(f"Workflow: {workflow_path}")
    print(f"Output directory: {output_dir}")
    
    # Upload the input image
    uploaded_filename = upload_image(input_image_path)
    if not uploaded_filename:
        print("Failed to upload input image")
        return False
    
    # Load the workflow
    try:
        with open(workflow_path, 'r') as f:
            workflow = json.load(f)
        print("Workflow loaded successfully")
    except Exception as e:
        print(f"Failed to load workflow: {e}")
        return False
    
    # Update the LoadImage node with the uploaded filename
    load_image_nodes = [node_id for node_id, node_data in workflow.items() 
                       if node_data.get("class_type") == "LoadImage"]
    
    if load_image_nodes:
        workflow[load_image_nodes[0]]["inputs"]["image"] = uploaded_filename
        print(f"Updated LoadImage node with: {uploaded_filename}")
    else:
        print("No LoadImage node found in workflow")
        return False
    
    # Update parameters if specified
    if denoise is not None:
        ksampler_nodes = [node_id for node_id, node_data in workflow.items() 
                         if node_data.get("class_type") == "KSampler"]
        if ksampler_nodes:
            workflow[ksampler_nodes[0]]["inputs"]["denoise"] = denoise
            print(f"Updated denoise parameter to: {denoise}")
    
    if steps is not None:
        ksampler_nodes = [node_id for node_id, node_data in workflow.items() 
                         if node_data.get("class_type") == "KSampler"]
        if ksampler_nodes:
            workflow[ksampler_nodes[0]]["inputs"]["steps"] = steps
            print(f"Updated steps parameter to: {steps}")
    
    if cfg is not None:
        ksampler_nodes = [node_id for node_id, node_data in workflow.items() 
                         if node_data.get("class_type") == "KSampler"]
        if ksampler_nodes:
            workflow[ksampler_nodes[0]]["inputs"]["cfg"] = cfg
            print(f"Updated CFG parameter to: {cfg}")
    
    if seed is not None:
        ksampler_nodes = [node_id for node_id, node_data in workflow.items() 
                         if node_data.get("class_type") == "KSampler"]
        if ksampler_nodes:
            workflow[ksampler_nodes[0]]["inputs"]["seed"] = seed
            print(f"Updated seed parameter to: {seed}")
    
    # Queue the prompt
    print("Queuing generation...", end="", flush=True)
    prompt_id = queue_prompt(workflow)
    
    if prompt_id:
        print(f" (ID: {prompt_id})")
        success = wait_for_completion(prompt_id, output_dir)
        return success
    else:
        print("\nFailed to queue generation")
        return False

def main():
    parser = argparse.ArgumentParser(description="Flux Img2Img Generator")
    parser.add_argument("input_image", help="Input image file path")
    parser.add_argument("-w", "--workflow", default="./flux-img2img.json", help="Workflow JSON file")
    parser.add_argument("-o", "--output", default="./flux-img2img-output", help="Output directory")
    parser.add_argument("--denoise", type=float, help="Denoise value (0.0-1.0)")
    parser.add_argument("--steps", type=int, help="Number of steps")
    parser.add_argument("--cfg", type=float, help="CFG value")
    parser.add_argument("--seed", type=int, help="Random seed")
    
    args = parser.parse_args()
    
    # Verify input image exists
    if not os.path.exists(args.input_image):
        print(f"Error: Input image '{args.input_image}' not found")
        return 1
    
    # Run img2img transformation
    success = run_img2img(
        input_image_path=args.input_image,
        workflow_path=args.workflow,
        output_dir=args.output,
        denoise=args.denoise,
        steps=args.steps,
        cfg=args.cfg,
        seed=args.seed
    )
    
    if success:
        print(f"\n✓ Img2Img transformation completed successfully!")
        print(f"Check {args.output}/ for results")
        return 0
    else:
        print(f"\n✗ Img2Img transformation failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())