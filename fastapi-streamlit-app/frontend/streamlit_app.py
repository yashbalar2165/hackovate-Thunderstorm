import streamlit as st
import requests

# Set the title of the Streamlit app
st.title("FastAPI and Streamlit Application")

# Define a function to call the FastAPI backend
def call_backend(endpoint):
    response = requests.get(f"http://localhost:8000/{endpoint}")
    return response.json()

# Create a sidebar for navigation
st.sidebar.title("Navigation")
options = st.sidebar.radio("Select an option", ["Home", "Data"])

if options == "Home":
    st.write("Welcome to the FastAPI and Streamlit application!")
    st.write("Use the sidebar to navigate through the app.")
elif options == "Data":
    st.write("Fetching data from the FastAPI backend...")
    data = call_backend("data")  # Replace 'data' with your actual endpoint
    st.write(data)