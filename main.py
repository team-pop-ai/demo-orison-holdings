import os
import json
import uuid
from typing import Dict, Any, List
from fastapi import FastAPI, File, UploadFile, Request, HTTPException, Form
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import anthropic
import uvicorn
from utils.document_processor import extract_text_from_pdf, generate_submission_doc, generate_proposal_doc

app = FastAPI()

# Static files and templates
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Storage for uploaded files and processed data
uploaded_files = {}
workflow_data = {}

def load_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default if default is not None else []

@app.get("/")
async def dashboard(request: Request):
    return templates.TemplateResponse(
        request=request, 
        name="index.html",
        context={"title": "Orison Holdings Insurance Workflow"}
    )

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    
    file_id = str(uuid.uuid4())
    file_content = await file.read()
    
    # Extract text from PDF
    try:
        extracted_text = extract_text_from_pdf(file_content)
        uploaded_files[file_id] = {
            "filename": file.filename,
            "content": file_content,
            "text": extracted_text,
            "size": len(file_content)
        }
        workflow_data[file_id] = {"step": "uploaded"}
        
        return {
            "file_id": file_id,
            "filename": file.filename,
            "size": len(file_content),
            "pages_extracted": len(extracted_text.split('\n\n'))
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process PDF: {str(e)}")

@app.post("/analyze")
async def analyze_policy(request: Request):
    body = await request.json()
    file_id = body.get("file_id")
    
    if not file_id or file_id not in uploaded_files:
        raise HTTPException(status_code=400, detail="Invalid file ID")
    
    policy_text = uploaded_files[file_id]["text"]
    if not policy_text.strip():
        raise HTTPException(status_code=400, detail="No text extracted from document")
    
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    
    system_prompt = """You are an insurance policy analysis expert. Extract structured data from the provided policy document and provide page citations for all data points.

Extract the following information:
- Policy limits and deductibles
- Coverage types and exclusions
- Premium amounts and effective dates
- Carrier information and policy numbers
- Additional insureds and certificate requirements
- Risk factors and unusual terms

Format your response as JSON with the following structure:
{
  "policy_summary": {
    "carrier": "string",
    "policy_number": "string",
    "effective_date": "string",
    "expiration_date": "string",
    "total_premium": "string"
  },
  "coverage_details": [
    {
      "coverage_type": "string",
      "limit": "string",
      "deductible": "string",
      "page_citation": "page X"
    }
  ],
  "exclusions": ["string with page citations"],
  "additional_insureds": ["string with page citations"],
  "risk_factors": ["string with confidence score"],
  "quality_flags": ["unusual terms or coverage gaps"]
}

Include page numbers and confidence scores. Flag any unusual terms for human review."""

    try:
        msg = client.messages.create(
            model=os.environ.get("ANTHROPIC_MODEL", "claude-3-sonnet-20240229"),
            max_tokens=4000,
            system=system_prompt,
            messages=[{"role": "user", "content": f"Analyze this insurance policy document:\n\n{policy_text[:8000]}"}],
        )
        
        analysis_result = msg.content[0].text
        workflow_data[file_id]["analysis"] = analysis_result
        workflow_data[file_id]["step"] = "analyzed"
        
        return {"result": analysis_result, "file_id": file_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")

@app.post("/generate-submission")
async def generate_submission(request: Request):
    body = await request.json()
    file_id = body.get("file_id")
    business_info = body.get("business_info", {})
    
    if not file_id or file_id not in workflow_data:
        raise HTTPException(status_code=400, detail="Invalid file ID")
    
    if "analysis" not in workflow_data[file_id]:
        raise HTTPException(status_code=400, detail="Policy must be analyzed first")
    
    analysis = workflow_data[file_id]["analysis"]
    carriers = load_json("data/carriers.json", [])
    
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    
    system_prompt = """You are an insurance submission specialist. Generate a professional submission package based on the policy analysis and business information provided.

Create a comprehensive submission that includes:
- Executive summary of coverage needs
- Business description and risk profile
- Current coverage summary with gaps identified
- Submission requirements for target carriers
- Risk management recommendations
- Supporting documentation checklist

Format as a professional document ready for carrier submission. Include specific data points with citations from the original analysis."""

    submission_prompt = f"""Policy Analysis:
{analysis}

Business Information:
{json.dumps(business_info)}

Available Carriers:
{json.dumps(carriers[:3])}

Generate a comprehensive submission package for this insurance renewal."""

    try:
        msg = client.messages.create(
            model=os.environ.get("ANTHROPIC_MODEL", "claude-3-sonnet-20240229"),
            max_tokens=4000,
            system=system_prompt,
            messages=[{"role": "user", "content": submission_prompt}],
        )
        
        submission_result = msg.content[0].text
        
        # Generate document
        doc_path = generate_submission_doc(submission_result, file_id)
        
        workflow_data[file_id]["submission"] = submission_result
        workflow_data[file_id]["submission_doc"] = doc_path
        workflow_data[file_id]["step"] = "submission_generated"
        
        return {"result": submission_result, "document_path": doc_path, "file_id": file_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Submission generation failed: {str(e)}")

@app.post("/compare-quotes")
async def compare_quotes(request: Request):
    body = await request.json()
    file_id = body.get("file_id")
    
    if not file_id or file_id not in workflow_data:
        raise HTTPException(status_code=400, detail="Invalid file ID")
    
    # Load sample quotes
    sample_quotes = load_json("data/sample_quotes.json", [])
    
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    
    system_prompt = """You are an insurance quote comparison specialist. Analyze the provided quotes and create a comprehensive comparison report.

Compare quotes on:
- Premium costs (total and by coverage)
- Coverage limits and deductibles
- Policy terms and conditions
- Carrier financial strength
- Service capabilities
- Value proposition

Provide recommendations based on coverage adequacy, cost-effectiveness, and carrier reputation. Highlight any coverage gaps or concerns."""

    try:
        msg = client.messages.create(
            model=os.environ.get("ANTHROPIC_MODEL", "claude-3-sonnet-20240229"),
            max_tokens=4000,
            system=system_prompt,
            messages=[{"role": "user", "content": f"Compare these insurance quotes:\n\n{json.dumps(sample_quotes[:5], indent=2)}"}],
        )
        
        comparison_result = msg.content[0].text
        workflow_data[file_id]["quote_comparison"] = comparison_result
        workflow_data[file_id]["step"] = "quotes_compared"
        
        return {"result": comparison_result, "quotes": sample_quotes[:5], "file_id": file_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Quote comparison failed: {str(e)}")

@app.post("/generate-proposal")
async def generate_proposal(request: Request):
    body = await request.json()
    file_id = body.get("file_id")
    selected_quote = body.get("selected_quote")
    
    if not file_id or file_id not in workflow_data:
        raise HTTPException(status_code=400, detail="Invalid file ID")
    
    if "quote_comparison" not in workflow_data[file_id]:
        raise HTTPException(status_code=400, detail="Quotes must be compared first")
    
    comparison = workflow_data[file_id]["quote_comparison"]
    
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    
    system_prompt = """You are creating a client-facing insurance proposal. Generate a professional, branded proposal document that includes:

- Executive summary of recommended coverage
- Detailed coverage breakdown with benefits
- Premium summary and payment options
- Policy highlights and key features
- Implementation timeline
- Next steps and contact information

Use professional insurance industry language. Make it clear, compelling, and client-focused."""

    proposal_prompt = f"""Quote Comparison Analysis:
{comparison}

Selected Quote Details:
{json.dumps(selected_quote)}

Create a client proposal for Orison Holdings Insurance recommending this coverage solution."""

    try:
        msg = client.messages.create(
            model=os.environ.get("ANTHROPIC_MODEL", "claude-3-sonnet-20240229"),
            max_tokens=4000,
            system=system_prompt,
            messages=[{"role": "user", "content": proposal_prompt}],
        )
        
        proposal_result = msg.content[0].text
        
        # Generate document
        doc_path = generate_proposal_doc(proposal_result, file_id)
        
        workflow_data[file_id]["proposal"] = proposal_result
        workflow_data[file_id]["proposal_doc"] = doc_path
        workflow_data[file_id]["step"] = "complete"
        
        return {"result": proposal_result, "document_path": doc_path, "file_id": file_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Proposal generation failed: {str(e)}")

@app.get("/download/{file_id}")
async def download_file(file_id: str, doc_type: str = "submission"):
    if file_id not in workflow_data:
        raise HTTPException(status_code=404, detail="File not found")
    
    doc_key = f"{doc_type}_doc"
    if doc_key not in workflow_data[file_id]:
        raise HTTPException(status_code=404, detail="Document not found")
    
    file_path = workflow_data[file_id][doc_key]
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")
    
    return FileResponse(
        file_path,
        media_type="application/pdf",
        filename=f"orison_{doc_type}_{file_id[:8]}.pdf"
    )

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)