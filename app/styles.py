CSS_STYLES = """
<style>
/* Main container */
.stMain {
    max-width: 80%;  /* Adjust the width as needed */
    margin-left: 0;   /* Move the container to the left */
    padding-left: 2rem;  /* Add some padding for better spacing */
    display: flex;
    flex-direction: column;
    width: 100%;
    overflow: auto;
    -webkit-box-align: center;
    align-items: left;
}
.stMainBlockContainer
{
    max-width: none;
}
div[class^='st-key-tree_elem'], div[class*='st-key-tree_elem']
{
    max-height: 20px;
    margin: 0;
    padding: 0;
}
</style>
"""
