#!/usr/bin/env python3
"""
Universal ComfyUI Img2Img Generator
Transforms images using any ComfyUI model with img2img pipeline
"""

import json
import urllib.request
import urllib.parse
import sys
import time
import os
import random
import argparse

# Server configuration
SERVER_ADDRESS = "192.168.0.49:8188"
CLIENT_ID = "universal_img2img_generator"

def upload_image(image_path):
    """Upload an image to ComfyUI server"""
    print(f"Uploading image: {image_path}")
    
    try:
        with open(image_path, "rb") as f:
            files = {"image": f}
            data = {"overwrite": "true"}
            
            # Build multipart form data
            boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
            body = []
            
            # Add file data
            body.append(f"--{boundary}".encode())
            body.append(f'Content-Disposition: form-data; name="image"; filename="{os.path.basename(image_path)}"'.encode())
            body.append(b"Content-Type: image/jpeg")
            body.append(b"")
            body.append(f.read())
            
            # Add overwrite data
            body.append(f"--{boundary}".encode())
            body.append(b'Content-Disposition: form-data; name="overwrite"')
            body.append(b"")
            body.append(b"true")
            
            body.append(f"--{boundary}--".encode())
            body_bytes = b"\r\n".join(body)
            
            req = urllib.request.Request(f"http://{SERVER_ADDRESS}/upload/image", data=body_bytes)
            req.add_header('Content-Type', f'multipart/form-data; boundary={boundary}')
            
            with urllib.request.urlopen(req) as response:
                result = json.loads(response.read())
                filename = result.get("name")
                print(f"  ✓ Image uploaded successfully: {filename}")
                return filename
    except Exception as e:
        print(f"  ❌ Error uploading image: {e}")
        return None

def queue_prompt(workflow):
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

def get_history(prompt_id):
    """Get the history for a specific prompt"""
    try:
        with urllib.request.urlopen(f"http://{SERVER_ADDRESS}/history/{prompt_id}") as response:
            return json.loads(response.read())
    except Exception as e:
        print(f"Error getting history: {e}")
        return None

def download_image(filename, subfolder="", output_dir="./img2img-output"):
    """Download an image from ComfyUI server and save locally"""
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
    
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
        local_path = os.path.join(output_dir, local_filename)
        
        with open(local_path, 'wb') as f:
            f.write(image_data)
        
        return local_path
    except Exception as e:
        print(f"Error downloading image: {e}")
        return None

def wait_for_completion(prompt_id, timeout=1800, output_dir="./img2img-output"):
    """Wait for a prompt to complete and download generated images"""
    start_time = time.time()
    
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

def load_img2img_workflow(workflow_path, input_image_filename, prompt_text, negative_prompt_text):
    """Load and modify an img2img workflow for the specific input"""
    try:
        with open(workflow_path, 'r') as f:
            workflow = json.load(f)
        print(f"Workflow loaded successfully from: {workflow_path}")
    except Exception as e:
        print(f"Failed to load workflow: {e}")
        return None
    
    # Find and update LoadImage nodes
    load_image_nodes = [node_id for node_id, node_data in workflow.items() 
                       if node_data.get("class_type") == "LoadImage"]
    
    if load_image_nodes:
        workflow[load_image_nodes[0]]["inputs"]["image"] = input_image_filename
        print(f"Updated LoadImage node with: {input_image_filename}")
    else:
        print("No LoadImage node found in workflow")
        return None
    
    # Find and update CLIPTextEncode nodes for positive prompt
    clip_text_encode_nodes = [node_id for node_id, node_data in workflow.items() 
                            if node_data.get("class_type") == "CLIPTextEncode"]
    
    if len(clip_text_encode_nodes) >= 2:
        # Assume first is positive, second is negative
        workflow[clip_text_encode_nodes[0]]["inputs"]["text"] = prompt_text
        workflow[clip_text_encode_nodes[1]]["inputs"]["text"] = negative_prompt_text
        print("Updated CLIPTextEncode nodes with custom prompts")
    elif len(clip_text_encode_nodes) == 1:
        # Only one text encode node, assume it's positive
        workflow[clip_text_encode_nodes[0]]["inputs"]["text"] = prompt_text
        print("Updated CLIPTextEncode node with custom prompt")
    else:
        print("No CLIPTextEncode nodes found in workflow")
        return None
    
    return workflow

def run_img2img(input_image_path, workflow_path, prompt, negative_prompt="", output_dir="./img2img-output", 
               denoise=None, steps=None, cfg=None, seed=None):
    """Run img2img transformation with any model"""
    print(f"Universal ComfyUI Img2Img Generator")
    print("=" * 40)
    print(f"Input image: {input_image_path}")
    print(f"Workflow file: {workflow_path}")
    print(f"Output directory: {output_dir}")
    print(f"Prompt: {prompt[:60]}...")
    if negative_prompt:
        print(f"Negative prompt: {negative_prompt[:60]}...")
    
    # Upload the input image
    uploaded_filename = upload_image(input_image_path)
    if not uploaded_filename:
        print("Failed to upload input image")
        return False
    
    # Load and modify the workflow
    workflow = load_img2img_workflow(workflow_path, uploaded_filename, prompt, negative_prompt)
    if not workflow:
        print("Failed to load or modify workflow")
        return False
    
    # Update parameters if specified
    if denoise is not None or steps is not None or cfg is not None or seed is not None:
        ksampler_nodes = [node_id for node_id, node_data in workflow.items() 
                         if node_data.get("class_type") == "KSampler"]
        
        if ksampler_nodes:
            if denoise is not None:
                workflow[ksampler_nodes[0]]["inputs"]["denoise"] = denoise
                print(f"Updated denoise parameter to: {denoise}")
            
            if steps is not None:
                workflow[ksampler_nodes[0]]["inputs"]["steps"] = steps
                print(f"Updated steps parameter to: {steps}")
            
            if cfg is not None:
                workflow[ksampler_nodes[0]]["inputs"]["cfg"] = cfg
                print(f"Updated CFG parameter to: {cfg}")
            
            if seed is not None:
                workflow[ksampler_nodes[0]]["inputs"]["seed"] = seed
                print(f"Updated seed parameter to: {seed}")
    
    # Queue the prompt
    print("\nQueuing generation...", end="", flush=True)
    prompt_id = queue_prompt(workflow)
    
    if prompt_id:
        print(f" (ID: {prompt_id})")
        print("Waiting for completion...", end="", flush=True)
        
        success = wait_for_completion(prompt_id, timeout=1800, output_dir=output_dir)
        if success:
            print("✓ Image generation completed successfully!")
        else:
            print("✗ Image generation failed or timed out")
        return success
    else:
        print("\n✗ Failed to queue image generation")
        return False

def main():
    parser = argparse.ArgumentParser(description="Universal ComfyUI Img2Img Generator")
    parser.add_argument("input_image", help="Input image file path")
    parser.add_argument("-i", "--input", required=True, help="Input JSON workflow file")
    parser.add_argument("-p", "--prompt", required=True, help="Positive prompt text")
    parser.add_argument("-n", "--negative", default="", help="Negative prompt text")
    parser.add_argument("-o", "--output", default="./img2img-output", help="Output directory")
    parser.add_argument("--denoise", type=float, help="Denoise value (0.0-1.0)")
    parser.add_argument("--steps", type=int, help="Number of steps")
    parser.add_argument("--cfg", type=float, help="CFG value")
    parser.add_argument("--seed", type=int, help="Random seed")
    
    args = parser.parse_args()
    
    # Verify input image exists
    if not os.path.exists(args.input_image):
        print(f"Error: Input image '{args.input_image}' not found.")
        return 1
    
    # Verify workflow file exists
    if not os.path.exists(args.input):
        print(f"Error: Workflow file '{args.input}' not found.")
        return 1
    
    # Run img2img transformation
    success = run_img2img(
        input_image_path=args.input_image,
        workflow_path=args.input,
        prompt=args.prompt,
        negative_prompt=args.negative,
        output_dir=args.output,
        denoise=args.denoise,
        steps=args.steps,
        cfg=args.cfg,
        seed=args.seed
    )
    
    if success:
        print(f"\nImage successfully generated and saved to: {args.output}/")
    else:
        print(f"\nImage generation failed.")
        return 1

if __name__ == "__main__":
    sys.exit(main())